"""The MI service's HTTP surface (`plans/bl15-mission-start/
plan-stage2.md` Implementation Plan Stage 2) -- mirrors `brain-layer/src/
server.py`'s shape (stdlib `http.server.ThreadingHTTPServer`, a
`_make_handler(...)` factory closing over the server's collaborators,
`_respond_json`, an owning class with `open()`/`close()`/`serve_forever()`/
`port`/context manager) -- the established stdlib-only convention every
other subproject's HTTP seam already follows (root `CLAUDE.md`/`AGENTS.md`:
a new dependency is an escalation-worthy decision, not a routine one).

Routes:

- `GET /health` -- `{"ok": True}`.
- `PUT /missions/{key}` -- the `.miz` bytes as the request body. **Trusts
  the `key` named in the URL; does not re-derive or verify it against the
  uploaded bytes' own hash** (plan, "Amended 2026-12-04, later the same
  day": the bytes received are always DCS's temp copy, while `key` is a
  hash over the *original* file's tables, computed by the collector
  (Stage 4) -- hashing the uploaded temp-copy bytes would produce a
  different value even for an unchanged mission, since DCS re-serialises
  every table into the temp copy (finding 3), so a bytes-vs-key check
  would reject every normal upload. `miz.mission_key.mission_key` stays
  in this subproject only for the collector-parity hash test
  (`tests/test_miz_mission_key.py`) -- nothing in this service calls it
  anymore). Idempotent: a key with an already-stored route is returned
  without re-parsing. Otherwise runs Stage 1's model-free `runtime.
  route_read.read_route` synchronously (seconds, no model, no world
  model), stores the result, and returns it.
- `POST /readings/{key}/full` -- queues (or, idempotently, returns the
  state of) a full `interpret(...)` run for `key`. `400` if no route was
  ever stored for `key` (`RunManager.request_full`'s own `ValueError`).
- `POST /readings/{key}/finish-without-answers`, `POST
  /readings/{key}/cancel` -- both always `200`, even for an unknown key
  (`RunManager`'s own no-op-on-unknown-key posture) -- a caller racing a
  run's own natural completion against its own cancel request should
  never see an error for that race.
- `GET /readings/{key}` -- `{state, start_kind, route, reading, reason}`.
  `404` only when nothing at all is known for `key` (never `PUT`); every
  other state (including `failed`/`cancelled`) is a `200` with `state`
  naming it.
- `GET /brief/current` -- the most-recently-started mission key's pilot
  brief page JSON (`schema.pilot_brief_page.build_pilot_brief_json`,
  `plans/mi-brief-prose/plan.md` Stage 6; "current" = `RunManager.
  current_key()`, in-memory, reset on service restart). `404` with a
  clear reason if no mission has ever started this process, or no
  reading exists yet for the current key.
- `GET /page-config` -- `{"chart_viewer_url": str | None}`, the
  raster chart viewer the brief page's Map tab embeds
  (`--chart-viewer-url`; 2026-12-10, user: "embed the raster chart
  viewer. IP from petrobrain config file."). `None` when not given.
- `GET /brief/<key>/images/<n>.png` -- streams the `n`-th (0-indexed)
  `l10n/DEFAULT` briefing-image file straight from the stored `.miz`'s
  zip member, `Content-Type: image/png`. `404` for an unknown key or an
  out-of-range `n`.
- `POST /missions/{key}/send-waypoints` -- the pilot's Send
  (`plans/waypoints/plan.md` Stage 2): same body as `nav-recompute`,
  resolved the same way, then pushed whole to body-layer's waypoint API
  (`--body-layer-url`, `service.waypoint_sender`). `503` without a URL,
  `400` if any row is unresolved (nothing sent), `502` if body-layer
  fails, `200 {"ok": true, "count": n}`.
- Anything else is served as a static file from `static_dir` (the pilot
  brief page itself, `static/index.html`) -- mirrors `raster_chart_
  viewer/server.py`'s own `_serve_static`/`_guess_static_content_type`
  (same traversal-safety check, same content-type table), not a new
  pattern (root `CLAUDE.md`, "Do not reinvent the wheel").

**No `DELETE`, no listing route** -- nothing in the plan's Stage 2
description calls for either, and this service has no multi-tenant
cleanup story yet (readings simply accumulate under `--readings-dir`,
same as the plan's own "third-party missions never near version
control" framing, not a cache this process manages the lifetime of)."""

from __future__ import annotations

import dataclasses
import json
import logging
import re
import zipfile
from collections.abc import Mapping
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import TracebackType
from typing import Any, Self
from urllib.parse import urlparse

from miz.reader import MAX_IMAGE_MEMBER_BYTES, MizParseError, read_capped_zip_member
from runtime.route_read import RouteRead, read_briefing_images, read_route
from schema.pilot_brief_page import build_pilot_brief_json
from service.nav_edit import NavEditWaypoint, recompute_nav_table, resolve_wp0_mgrs
from service.runs import BAD_MISSION_FILE_EXCEPTIONS, RunManager
from service.store import ReadingStore, is_valid_key
from service.waypoint_sender import WaypointSendError, rows_to_wire, send_waypoints
from world_enrich.world_model_client import WorldModelClient, WorldModelClientError

logger = logging.getLogger(__name__)

#: Loopback by default -- mirrors `brain-layer/src/server.py`'s own
#: reasoning: U3 runs this service in its own Mac terminal tab, same box
#: as body-layer unless the user says otherwise (`--host 0.0.0.0` then).
DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 7802

#: `mission-interpreter/static/`, sibling to `src/` and `tests/` -- same
#: layout `raster_chart_viewer/src/raster_chart_viewer/__main__.py`'s own
#: `_DEFAULT_STATIC_DIR` already established.
DEFAULT_STATIC_DIR = Path(__file__).resolve().parent.parent.parent / "static"

_HEALTH_PATH = "/health"
_MISSIONS_PREFIX = "/missions/"
_READINGS_PREFIX = "/readings/"
_FULL_SUFFIX = "/full"
_FINISH_SUFFIX = "/finish-without-answers"
_CANCEL_SUFFIX = "/cancel"
_NAV_RECOMPUTE_SUFFIX = "/nav-recompute"
_SEND_WAYPOINTS_SUFFIX = "/send-waypoints"
_BRIEF_CURRENT_PATH = "/brief/current"
_PAGE_CONFIG_PATH = "/page-config"
_BRIEF_IMAGE_RE = re.compile(r"^/brief/(?P<key>[^/]+)/images/(?P<index>\d+)\.png$")

#: Caps `PUT /missions/{key}`'s request body -- collector and MI each
#: declare their own literal (module independence, no shared tuning
#: loader outside body-layer). 6x the one measured 16 MB real sample
#: (plan's "Constants checked" section), a first cut, not a tuned ceiling.
#: Also doubles as `POST /missions/{key}/nav-recompute`'s own body cap
#: (`_read_body` is shared by both routes) -- the pilot's current
#: waypoint array is small by construction (dozens of waypoints at
#: most), so reusing this existing cap needs no second, independently-
#: sized constant.
MAX_MIZ_BODY_BYTES = 100 * 1024 * 1024

#: Caps the number of waypoint entries `POST /missions/{key}/
#: nav-recompute` will walk -- a protocol bound, not a behaviour
#: constant (the real pilot-brief UI never sends more than a few dozen
#: rows; this is well above any real route). `MAX_MIZ_BODY_BYTES` above
#: caps request *bytes*, but a minimal waypoint object is small enough
#: that the byte cap alone still permits roughly a million-plus entries,
#: and `recompute_nav_table` makes one synchronous world-model HTTP call
#: per non-blank-`mgrs` row against world-model's single-threaded server
#: -- an oversized array would wedge every other caller's query for the
#: duration ([[MI-B9]], security deep analysis). Same shape as
#: world-model's own `_MAX_KIND_FILTERS` guard.
_MAX_NAV_EDIT_WAYPOINTS = 500

#: Same content-type table `raster_chart_viewer/server.py` already
#: established for its own static page -- not a new pattern.
_STATIC_CONTENT_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".js": "application/javascript",
    ".css": "text/css",
    ".png": "image/png",
    ".svg": "image/svg+xml",
    ".txt": "text/plain; charset=utf-8",
    ".json": "application/json",
}


def _guess_static_content_type(path: Path) -> str:
    return _STATIC_CONTENT_TYPES.get(path.suffix.lower(), "application/octet-stream")


def _key_from(path: str, prefix: str, suffix: str = "") -> str | None:
    """Extracts the `{key}` segment from `prefix{key}suffix`, or `None` if
    `path` doesn't have that shape (including an empty or malformed key --
    `is_valid_key` is the caller's job, this only extracts the substring)."""
    if not path.startswith(prefix) or not path.endswith(suffix):
        return None
    key = path[len(prefix) : len(path) - len(suffix)] if suffix else path[len(prefix) :]
    return key or None


def _theatre_from_understanding(understanding: Mapping[str, Any]) -> str | None:
    """`understanding["theatre"]`'s own `Tagged[str]` JSON shape (`{
    "value": ..., ...}`) unwrapped to the plain string, or `None` if
    absent/malformed -- a distinct small helper from `schema.
    pilot_brief_page._tagged_value`/`service.runs._tagged_value`, since
    both of those only unwrap a `Tagged` value that is itself a mapping
    (briefing facts/narrative); `theatre`'s own value is a plain `str`."""
    tagged = understanding.get("theatre")
    if not isinstance(tagged, Mapping):
        return None
    value = tagged.get("value")
    return value if isinstance(value, str) and value else None


def _optional_number(value: Any, index: int, field: str) -> float | None:
    """`None`, or a JSON number (not a bool) as a float; else `ValueError`."""
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise ValueError(f"waypoint {index}: {field} must be a number")  # noqa: TRY004
    return float(value)


def _parse_nav_edit_waypoints(data: Any) -> list[NavEditWaypoint]:
    """The request body of `POST /missions/{key}/nav-recompute`: a JSON
    array of `{"place_name": str | null, "mgrs": str | null,
    "defined_by": "mgrs" | "leg" | "snail" (optional, default "mgrs"),
    "snail": str | null,
    "course_deg": number | null, "distance_km": number | null}`, the
    pilot's whole current non-WP0 waypoint list in order. Raises
    `ValueError` (caller turns this into a `400`) on any other shape."""
    if not isinstance(data, list):
        raise ValueError(  # noqa: TRY004
            "request body must be a JSON array of waypoints"
        )
    if len(data) > _MAX_NAV_EDIT_WAYPOINTS:
        raise ValueError(
            f"waypoint array has {len(data)} entries, more than the "
            f"{_MAX_NAV_EDIT_WAYPOINTS} a real route can ever need"
        )
    waypoints: list[NavEditWaypoint] = []
    for index, item in enumerate(data):
        if not isinstance(item, Mapping):
            raise ValueError(f"waypoint {index} is not a JSON object")  # noqa: TRY004
        place_name = item.get("place_name")
        mgrs = item.get("mgrs")
        if place_name is not None and not isinstance(place_name, str):
            raise ValueError(f"waypoint {index}: place_name must be a string")
        if mgrs is not None and not isinstance(mgrs, str):
            raise ValueError(f"waypoint {index}: mgrs must be a string")
        defined_by = item.get("defined_by", "mgrs")
        if defined_by not in ("mgrs", "leg", "snail"):
            raise ValueError(
                f"waypoint {index}: defined_by must be 'mgrs', 'leg' or 'snail'"
            )
        snail = item.get("snail")
        if snail is not None and not isinstance(snail, str):
            raise ValueError(f"waypoint {index}: snail must be a string")
        course_deg = _optional_number(item.get("course_deg"), index, "course_deg")
        distance_km = _optional_number(item.get("distance_km"), index, "distance_km")
        waypoints.append(
            NavEditWaypoint(
                place_name=place_name,
                mgrs=mgrs,
                defined_by=defined_by,
                course_deg=course_deg,
                distance_km=distance_km,
                snail=snail,
            )
        )
    return waypoints


def _make_handler(
    store: ReadingStore,
    manager: RunManager,
    static_dir: Path,
    chart_viewer_url: str | None = None,
    body_layer_url: str | None = None,
) -> type[BaseHTTPRequestHandler]:
    resolved_static_dir = static_dir.resolve()

    class MissionInterpreterRequestHandler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            path = urlparse(self.path).path
            if path == _HEALTH_PATH:
                self._respond_json(200, {"ok": True})
                return
            key = _key_from(path, _READINGS_PREFIX)
            if key is not None:
                self._handle_get_reading(key)
                return
            if path == _BRIEF_CURRENT_PATH:
                self._handle_get_brief_current()
                return
            if path == _PAGE_CONFIG_PATH:
                self._respond_json(200, {"chart_viewer_url": chart_viewer_url})
                return
            image_match = _BRIEF_IMAGE_RE.match(path)
            if image_match is not None:
                self._handle_get_brief_image(
                    image_match["key"], int(image_match["index"])
                )
                return
            self._serve_static(path)

        def do_PUT(self) -> None:
            path = urlparse(self.path).path
            key = _key_from(path, _MISSIONS_PREFIX)
            if key is not None:
                self._handle_put_mission(key)
                return
            self._respond_json(404, {"error": f"not found: {path}"})

        def do_POST(self) -> None:
            path = urlparse(self.path).path
            full_key = _key_from(path, _READINGS_PREFIX, _FULL_SUFFIX)
            if full_key is not None:
                self._handle_post_full(full_key)
                return
            finish_key = _key_from(path, _READINGS_PREFIX, _FINISH_SUFFIX)
            if finish_key is not None:
                self._handle_post_finish(finish_key)
                return
            cancel_key = _key_from(path, _READINGS_PREFIX, _CANCEL_SUFFIX)
            if cancel_key is not None:
                self._handle_post_cancel(cancel_key)
                return
            nav_recompute_key = _key_from(path, _MISSIONS_PREFIX, _NAV_RECOMPUTE_SUFFIX)
            if nav_recompute_key is not None:
                self._handle_post_nav_recompute(nav_recompute_key)
                return
            send_waypoints_key = _key_from(
                path, _MISSIONS_PREFIX, _SEND_WAYPOINTS_SUFFIX
            )
            if send_waypoints_key is not None:
                self._handle_post_send_waypoints(send_waypoints_key)
                return
            self._respond_json(404, {"error": f"not found: {path}"})

        # -- handlers ---------------------------------------------------

        def _handle_get_reading(self, key: str) -> None:
            if not is_valid_key(key):
                self._respond_json(400, {"error": f"not a valid mission key: {key!r}"})
                return
            state = manager.state_of(key)
            if state is None:
                self._respond_json(404, {"error": f"no mission known for key {key!r}"})
                return
            route_data = store.load_route(key)
            self._respond_json(
                200,
                {
                    "state": state,
                    "start_kind": route_data.get("start_kind") if route_data else None,
                    "route": route_data.get("route") if route_data else None,
                    "reading": store.load_reading(key),
                    "reason": manager.reason_of(key),
                },
            )

        def _handle_put_mission(self, key: str) -> None:
            if not is_valid_key(key):
                self._respond_json(400, {"error": f"not a valid mission key: {key!r}"})
                return
            manager.clear_for_rebuild(key)
            data = self._read_body()
            if data is None:
                return

            if store.has_route(key):
                # Idempotent -- plan: "PUT on a key with a stored route
                # returns it without re-parsing."
                self._respond_json(200, store.load_route(key))
                manager.announce_mission_start(key)
                return

            # No key/bytes hash check here -- see the module docstring's
            # `PUT /missions/{key}` entry (revised 2026-12-04): `key` is
            # trusted as given, the collector's own responsibility.
            store.save_miz(key, data)
            try:
                result: RouteRead = read_route(store.miz_path(key))
            except BAD_MISSION_FILE_EXCEPTIONS as exc:
                # Same closed failure-reason vocabulary `RunManager._reason_for`
                # maps a full run's own `read_miz` failure to -- the route
                # read calls the identical parser, so a key whose bytes hash
                # correctly but don't parse as a `.miz` must fail the same
                # way here, not crash the request handler.
                logger.warning("PUT /missions/%s: bad mission file (%s)", key, exc)
                self._respond_json(400, {"error": f"bad mission file: {exc}"})
                return
            store.save_route(key, result)
            # Plan Stage 6: the own side's briefing-image filenames,
            # read once here (a second, cheap `read_miz` pass) and stored
            # in `images.json` -- never re-parsed by `GET /brief/...`.
            store.save_images(key, read_briefing_images(store.miz_path(key)))
            self._respond_json(200, store.load_route(key))
            manager.announce_mission_start(key)

        def _handle_get_brief_current(self) -> None:
            key = manager.current_key()
            if key is None:
                self._respond_json(404, {"error": "no mission has started yet"})
                return
            understanding = store.load_understanding(key)
            if understanding is None:
                self._respond_json(
                    404, {"error": f"no reading yet for current mission {key!r}"}
                )
                return
            page = build_pilot_brief_json(understanding)
            images = store.load_images(key)
            # `key` itself (so the page can build each image's URL) is a
            # service-level fact, not part of the stored `understanding.json`
            # `build_pilot_brief_json` reads -- added here, not there.
            page["key"] = key
            # `run_id` (`plans/mi-brief-nav-edit/plan.md`, Decision U1):
            # the page's own `localStorage` edit entries are keyed by
            # `(key, run_id)`, so a new `PUT` of this same key -- "a new
            # MI run" -- orphans the old entry even though `key` itself
            # didn't change.
            page["run_id"] = manager.current_run_seq()
            page["images"] = [
                {"index": index, "filename": name} for index, name in enumerate(images)
            ]
            self._respond_json(200, page)

        def _handle_get_brief_image(self, key: str, index: int) -> None:
            if not is_valid_key(key):
                self._respond_json(400, {"error": f"not a valid mission key: {key!r}"})
                return
            images = store.load_images(key)
            if index < 0 or index >= len(images):
                self._respond_json(
                    404, {"error": f"image index {index} out of range for {key!r}"}
                )
                return
            miz_path = store.miz_path(key)
            member = f"l10n/DEFAULT/{images[index]}"
            # [[MI-B6]]: a crafted/corrupted briefing-image entry must not
            # decompress unbounded (`read_capped_zip_member`'s own
            # docstring has the live-confirmed finding on why checking
            # `ZipInfo.file_size` alone is not enough) nor escape as a raw
            # traceback -- `read_capped_zip_member` folds every
            # decompression-time failure and an oversized entry into
            # `MizParseError`, so this widened `except` now only needs to
            # add that one type to the original `FileNotFoundError`/
            # `zipfile.BadZipFile` (the whole `.miz` itself missing or not
            # a valid zip at all, raised by the `ZipFile(...)` call below,
            # before any member is touched).
            try:
                with zipfile.ZipFile(miz_path) as archive:
                    data = read_capped_zip_member(
                        archive, member, MAX_IMAGE_MEMBER_BYTES
                    )
            except (FileNotFoundError, zipfile.BadZipFile, MizParseError) as exc:
                self._respond_json(
                    404, {"error": f"could not read image {index} for {key!r}: {exc}"}
                )
                return
            self.send_response(200)
            self.send_header("Content-Type", "image/png")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def _serve_static(self, path: str) -> None:
            relative = "index.html" if path == "/" else path.lstrip("/")
            candidate = (resolved_static_dir / relative).resolve()
            try:
                candidate.relative_to(resolved_static_dir)
            except ValueError:
                self._respond_json(403, {"error": "forbidden"})
                return
            if not candidate.is_file():
                self._respond_json(404, {"error": f"not found: {path}"})
                return
            data = candidate.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", _guess_static_content_type(candidate))
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def _handle_post_full(self, key: str) -> None:
            if not is_valid_key(key):
                self._respond_json(400, {"error": f"not a valid mission key: {key!r}"})
                return
            try:
                state = manager.request_full(key)
            except ValueError as exc:
                self._respond_json(400, {"error": str(exc)})
                return
            self._respond_json(200, {"state": state})

        def _handle_post_finish(self, key: str) -> None:
            if not is_valid_key(key):
                self._respond_json(400, {"error": f"not a valid mission key: {key!r}"})
                return
            manager.finish_without_answers(key)
            self._respond_json(200, {"ok": True})

        def _handle_post_cancel(self, key: str) -> None:
            if not is_valid_key(key):
                self._respond_json(400, {"error": f"not a valid mission key: {key!r}"})
                return
            manager.cancel(key)
            self._respond_json(200, {"ok": True})

        def _handle_post_nav_recompute(self, key: str) -> None:
            """`POST /missions/{key}/nav-recompute` (`plans/
            mi-brief-nav-edit/plan.md`): stateless, lookup-only -- writes
            nothing to `route.json`/`understanding.json`, called on
            every edit purely for display. `theatre` comes from the
            key's own stored `understanding.json` (the full run already
            resolved and tagged it); a key with only a route (no full
            reading yet) has no theatre known here, so this route
            answers `404` rather than guessing one."""
            if not is_valid_key(key):
                self._respond_json(400, {"error": f"not a valid mission key: {key!r}"})
                return
            route_data = store.load_route(key)
            if not route_data or not route_data.get("route"):
                self._respond_json(404, {"error": f"no stored route for key {key!r}"})
                return
            understanding = store.load_understanding(key)
            theatre = (
                _theatre_from_understanding(understanding)
                if understanding is not None
                else None
            )
            if theatre is None:
                self._respond_json(
                    404,
                    {
                        "error": f"no theatre known yet for key {key!r} -- "
                        "run a full reading first"
                    },
                )
                return

            raw_body = self._read_body()
            if raw_body is None:
                return
            try:
                body = json.loads(raw_body)
            except json.JSONDecodeError as exc:
                self._respond_json(400, {"error": f"invalid JSON body: {exc}"})
                return
            try:
                waypoints = _parse_nav_edit_waypoints(body)
            except ValueError as exc:
                self._respond_json(400, {"error": str(exc)})
                return

            wp0 = route_data["route"][0]
            world_client = WorldModelClient(
                base_url=manager.world_model_url, theatre=theatre
            )
            try:
                wp0_mgrs = manager.wp0_mgrs(
                    key,
                    lambda: resolve_wp0_mgrs(
                        world_client, float(wp0["x"]), float(wp0["y"])
                    ),
                )
                rows = recompute_nav_table(waypoints, wp0, world_client, wp0_mgrs)
            except WorldModelClientError as exc:
                self._respond_json(503, {"error": f"world-model unreachable: {exc}"})
                return
            self._respond_json(200, [dataclasses.asdict(row) for row in rows])

        def _handle_post_send_waypoints(self, key: str) -> None:
            """`POST /missions/{key}/send-waypoints` (`plans/waypoints/
            plan.md` Stage 2): the pilot's Send. Same body and same
            resolution as `nav-recompute`, then the whole list goes to
            body-layer (`waypoint_sender`). `503` with no `--body-layer-url`;
            any unresolved row -> `400`, nothing sent; body-layer failure ->
            `502`; success -> `200 {"ok": true, "count": n}`."""
            if body_layer_url is None:
                self._respond_json(
                    503, {"error": "no body-layer URL configured (--body-layer-url)"}
                )
                return
            if not is_valid_key(key):
                self._respond_json(400, {"error": f"not a valid mission key: {key!r}"})
                return
            route_data = store.load_route(key)
            if not route_data or not route_data.get("route"):
                self._respond_json(404, {"error": f"no stored route for key {key!r}"})
                return
            understanding = store.load_understanding(key)
            theatre = (
                _theatre_from_understanding(understanding)
                if understanding is not None
                else None
            )
            if theatre is None:
                self._respond_json(
                    404,
                    {
                        "error": f"no theatre known yet for key {key!r} -- "
                        "run a full reading first"
                    },
                )
                return

            raw_body = self._read_body()
            if raw_body is None:
                return
            try:
                body = json.loads(raw_body)
            except json.JSONDecodeError as exc:
                self._respond_json(400, {"error": f"invalid JSON body: {exc}"})
                return
            try:
                waypoints = _parse_nav_edit_waypoints(body)
            except ValueError as exc:
                self._respond_json(400, {"error": str(exc)})
                return

            # Same resolution as nav-recompute, but different downstream.
            wp0 = route_data["route"][0]
            world_client = WorldModelClient(
                base_url=manager.world_model_url, theatre=theatre
            )
            try:
                wp0_mgrs = manager.wp0_mgrs(
                    key,
                    lambda: resolve_wp0_mgrs(
                        world_client, float(wp0["x"]), float(wp0["y"])
                    ),
                )
                rows = recompute_nav_table(waypoints, wp0, world_client, wp0_mgrs)
            except WorldModelClientError as exc:
                self._respond_json(503, {"error": f"world-model unreachable: {exc}"})
                return

            try:
                wire = rows_to_wire(rows)
            except ValueError as exc:
                logger.warning("send-waypoints %s: refused, %s", key, exc)
                self._respond_json(400, {"error": str(exc)})
                return

            try:
                count = send_waypoints(body_layer_url, wire)
            except WaypointSendError as exc:
                logger.warning("send-waypoints %s: body-layer failed, %s", key, exc)
                self._respond_json(502, {"error": f"body-layer unreachable: {exc}"})
                return

            logger.info("send-waypoints %s: %d waypoints sent", key, count)
            self._respond_json(200, {"ok": True, "count": count})

        # -- plumbing -----------------------------------------------------

        def _read_body(self) -> bytes | None:
            """Same shape as `brain_layer/src/server.py`'s own
            `_read_body`: validates `Content-Length` before touching
            `rfile`, caps it at `MAX_MIZ_BODY_BYTES`, `None` (having
            already responded) on anything untrustworthy."""
            raw_header = self.headers.get("Content-Length", "0") or "0"
            try:
                length = int(raw_header)
            except ValueError:
                length = -1
            if length < 0:
                self._respond_json(
                    400, {"error": f"invalid Content-Length: {raw_header!r}"}
                )
                return None
            if length > MAX_MIZ_BODY_BYTES:
                self._respond_json(
                    400,
                    {
                        "error": f"Content-Length {length} exceeds "
                        f"{MAX_MIZ_BODY_BYTES} byte limit"
                    },
                )
                return None
            return self.rfile.read(length) if length > 0 else b""

        def _respond_json(self, status: int, body: Any) -> None:
            payload = json.dumps(body).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def log_message(self, format: str, *args: object) -> None:
            logger.debug("%s - %s", self.address_string(), format % args)

    return MissionInterpreterRequestHandler


class MissionInterpreterServer:
    """Owns the MI service's HTTP surface; mirrors `brain-layer`'s
    `BrainLayerServer`/`world-model`'s `WorldModelAPIServer` shape."""

    def __init__(
        self,
        store: ReadingStore,
        manager: RunManager,
        host: str = DEFAULT_HOST,
        port: int = DEFAULT_PORT,
        static_dir: Path = DEFAULT_STATIC_DIR,
        chart_viewer_url: str | None = None,
        body_layer_url: str | None = None,
    ) -> None:
        self._store = store
        self._chart_viewer_url = chart_viewer_url
        self._body_layer_url = body_layer_url
        self._manager = manager
        self._host = host
        self._port = port
        self._static_dir = static_dir
        self._httpd: ThreadingHTTPServer | None = None

    def __enter__(self) -> Self:
        self.open()
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None:
        self.close()

    @property
    def port(self) -> int:
        if self._httpd is None:
            raise RuntimeError("call open() before reading port")
        return int(self._httpd.server_address[1])

    def open(self) -> None:
        self._httpd = ThreadingHTTPServer(
            (self._host, self._port),
            _make_handler(
                self._store,
                self._manager,
                self._static_dir,
                self._chart_viewer_url,
                self._body_layer_url,
            ),
        )
        logger.info(
            "mission-interpreter service listening on %s:%d", self._host, self.port
        )

    def close(self) -> None:
        if self._httpd is not None:
            self._httpd.shutdown()
            self._httpd.server_close()
            self._httpd = None

    def serve_forever(self) -> None:
        if self._httpd is None:
            raise RuntimeError("call open() before serve_forever()")
        self._httpd.serve_forever()
