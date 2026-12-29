"""The MI service's HTTP surface -- mirrors `brain-layer/src/server.py`'s
shape (stdlib `http.server.ThreadingHTTPServer`, a
`_make_handler(...)` factory closing over the server's collaborators,
`_respond_json`, an owning class with `open()`/`close()`/`serve_forever()`/
`port`/context manager) -- the established stdlib-only convention every
other subproject's HTTP seam already follows (root `CLAUDE.md`/`AGENTS.md`:
a new dependency is an escalation-worthy decision, not a routine one).

Routes:

- `GET /health` -- `{"ok": True}`.
- `PUT /missions/{key}` -- the `.miz` bytes as the request body. **Trusts
  the `key` named in the URL; does not re-derive or verify it against the
  uploaded bytes' own hash** (the bytes received are always DCS's temp
  copy, while `key` is a hash over the *original* file's tables, computed
  by the collector -- DCS re-serialises every table into the temp copy, so
  hashing the uploaded bytes would produce a different value even for an
  unchanged mission, and a bytes-vs-key check would reject every normal
  upload. `miz.mission_key.mission_key` stays in this subproject only for
  the collector-parity hash test (`tests/test_miz_mission_key.py`) --
  nothing in this service calls it). Idempotent: a key with an
  already-stored route is returned without re-parsing, except to populate
  presets in a legacy route. Otherwise runs the
  model-free `runtime.route_read.read_route` synchronously (seconds, no model, no world
  model), stores the result, and returns it.
- `POST /missions/{key}/start` -- no body; body-layer sends it on every
  mission start. Runs `PUT`'s opening steps (`--rebuild`'s
  clear, the airborne lock's reset); then, if a route is stored for
  `key`, returns it exactly as `PUT`'s stored-route branch does and
  announces the mission start (so `GET /brief/current` names it).
  `404` -- with nothing announced -- if no route is stored (never seen,
  or `--rebuild` just cleared it): the caller then sends the `.miz` by
  `PUT`. `400` for a malformed key.
- `POST /readings/{key}/full` -- queues (or, idempotently, returns the
  state of) a full `interpret(...)` run for `key`. `400` if no route was
  ever stored for `key` (`RunManager.request_full`'s own `ValueError`).
- `POST /readings/{key}/finish-without-answers`, `POST
  /readings/{key}/cancel` -- both always `200`, even for an unknown key
  (`RunManager`'s own no-op-on-unknown-key posture) -- a caller racing a
  run's own natural completion against its own cancel request should
  never see an error for that race.
- `GET /readings/{key}` -- `{state, start_kind, route, radio_presets_hz, reading, reason}`.
  The model-free route result exposes `radio_presets_hz` as cockpit radio
  names to channel-to-Hz tables. An empty table means no authored presets
  were found. A legacy cache can lack the field until the next start.
  `404` only when nothing at all is known for `key` (never `PUT`); every
  other state (including `failed`/`cancelled`) is a `200` with `state`
  naming it.
- `GET /brief/current` -- the most-recently-started mission key's pilot
  brief page JSON (`schema.pilot_brief_page.build_pilot_brief_json`;
  "current" = `RunManager.current_key()`, in-memory, reset on service
  restart). `404` with a
  clear reason if no mission has ever started this process, or no
  reading exists yet for the current key.
- `GET /page-config` -- `{"chart_viewer_url": str | None}`, the
  raster chart viewer the brief page's Map tab embeds
  (`--chart-viewer-url`, set from the Petrobrain config file). `None` when
  not given.
- `GET /brief/<key>/images/<n>.png` -- streams the `n`-th (0-indexed)
  `l10n/DEFAULT` briefing-image file straight from the stored `.miz`'s
  zip member, `Content-Type: image/png`. `404` for an unknown key or an
  out-of-range `n`.
- `POST /missions/{key}/send-waypoints` -- the pilot's Send: same body as `nav-recompute`,
  resolved the same way, then pushed whole to body-layer's waypoint API
  (`--body-layer-url`, `service.waypoint_sender`). `503` without a URL,
  `400` if any row is unresolved (nothing sent), `502` if body-layer
  fails, `200 {"ok": true, "count": n}`.
- `POST /missions/{key}/draw-route` -- the pilot's "Draw on map": same body and resolution as
  `send-waypoints`, then a new published "FPL" HQ sheet on the chart
  viewer (`--chart-viewer-url`, `service.chart_route_sender`). `503`
  without a URL, `400` if any row is unresolved (nothing drawn), `502`
  with the viewer's reason if it refuses or fails, `200 {"ok": true,
  "count": n, "sheet_id": id}`.
- `POST /missions/{key}/draw-allied` -- Allied operations' "Draw on map":
  no body; the listed allied
  flights' routes and friendly ground groups (1 km circles), from the
  stored reading, as new "allied flights"/"allied ground" sheets in the
  own coalition's colour. `503` without a URL, `409` nothing to draw,
  `502` with the viewer's reason, `200 {"ok": true, "flights": n,
  "ground": m}`.
- The pilot's edits, shared across devices: `GET /missions/{key}/edits/brief`
  and `GET /missions/{key}/edits/nav` (`?since=<revision>`) --
  `{"revision": n}` when unchanged since `since`, else `{"revision": n,
  "edits": ...}`, `{"revision": 0, "edits": null}` for a key never
  written; `PUT`/`DELETE /missions/{key}/edits/brief/{section_id}` (one
  section) and `PUT`/`DELETE /missions/{key}/edits/nav` (the whole plan),
  each `200 {"revision": n}`, `404` for a key with no stored mission.
  `DELETE` is the page's Reset.
- Anything else is served as a static file from `static_dir` (the pilot
  brief page itself, `static/index.html`) -- mirrors `raster_chart_
  viewer/server.py`'s own `_serve_static`/`_guess_static_content_type`
  (same traversal-safety check, same content-type table), not a new
  pattern.

**No listing route, and no `DELETE` beyond the edit Reset** -- nothing
needs either, and this service has no multi-tenant cleanup story
(readings simply accumulate under `--readings-dir`, kept away from version
control as third-party missions, not a cache this process manages the
lifetime of)."""

from __future__ import annotations

import dataclasses
import json
import logging
import math
import re
import zipfile
from collections.abc import Mapping
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import TracebackType
from typing import Any, Self
from urllib.parse import parse_qs, urlparse

from miz.reader import MAX_IMAGE_MEMBER_BYTES, MizParseError, read_capped_zip_member
from runtime.route_read import RouteRead, read_briefing_images, read_route
from schema.pilot_brief_page import briefing_loaded_fuel_kg, build_pilot_brief_json
from service.areas import (
    AreasInputError,
    FreeTextRead,
    compile_areas,
    drawn_rows,
    validate_areas,
)
from service.chart_route_sender import (
    ALLIED_FLIGHTS_SHEET_NAME,
    ALLIED_GROUND_SHEET_NAME,
    AREAS_SHEET_NAME,
    ChartRouteError,
    allied_flight_marks,
    allied_ground_marks,
    areas_marks,
    chart_mission_key,
    coalition_color,
    draw_route,
    publish_sheet,
    rows_to_marks,
    shape_count,
)
from service.help_pages import HELP_PAGES, render_formation
from service.nav_edit import (
    NavEditRow,
    NavEditWaypoint,
    recompute_nav_table,
    resolve_wp0_mgrs,
)
from service.runs import BAD_MISSION_FILE_EXCEPTIONS, RunManager
from service.store import (
    EditDoc,
    EditsFileError,
    ReadingStore,
    is_valid_key,
    is_valid_section_id,
)
from service.waypoint_sender import WaypointSendError, rows_to_wire, send_waypoints
from world_enrich.world_model_client import WorldModelClient, WorldModelClientError

logger = logging.getLogger(__name__)

#: Loopback by default -- mirrors `brain-layer/src/server.py`'s own
#: reasoning: this service runs in its own Mac terminal tab, same box as
#: body-layer unless the user says otherwise (`--host 0.0.0.0` then).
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
_DRAW_ROUTE_SUFFIX = "/draw-route"
_DRAW_ALLIED_SUFFIX = "/draw-allied"
_DRAW_AREAS_SUFFIX = "/draw-areas"
_BRIEF_CURRENT_PATH = "/brief/current"
_PAGE_CONFIG_PATH = "/page-config"
_BRIEF_IMAGE_RE = re.compile(r"^/brief/(?P<key>[^/]+)/images/(?P<index>\d+)\.png$")
_BINGO_RE = re.compile(
    r"^/missions/(?P<key>[0-9a-f]{64})/bingo/(?P<token>[0-9a-f]{32})$"
)
#: The shared edit documents: `/missions/{key}/edits/brief`,
#: `/missions/{key}/edits/brief/{section_id}`, `/missions/{key}/edits/nav`.
_EDITS_RE = re.compile(
    r"^/missions/(?P<key>[^/]+)/edits/(?P<doc>brief|nav|areas)(?:/(?P<section>[^/]+))?$"
)
#: Body-layer's lift-off signal -- the questions box (`edits/areas`) is
#: accepted on the ground only.
_AIRBORNE_SUFFIX = "/airborne"
#: Body-layer's per-mission-start signal, sent before any `.miz`.
_START_SUFFIX = "/start"
#: Accessing a stored mission can fail because of either file I/O or parsing.
_STORED_MISSION_ERRORS: tuple[type[Exception], ...] = (
    OSError,
    *BAD_MISSION_FILE_EXCEPTIONS,
)

#: Body caps for the edit routes (first cuts): one brief
#: section's edit -- a few paragraphs or a table of a few dozen rows -- and
#: the whole Navigation plan (`_MAX_NAV_EDIT_WAYPOINTS` rows, each with its
#: recomputed twin). Protocol bounds, not behaviour constants.
_MAX_BRIEF_SECTION_BODY_BYTES = 64 * 1024
_MAX_NAV_EDITS_BODY_BYTES = 256 * 1024
#: The questions box: five typed boxes, the free text and the drawn-row
#: choices (`service.areas`' own per-field caps sum well under this).
_MAX_AREAS_EDITS_BODY_BYTES = 64 * 1024
#: An over-cap body up to this size is read and dropped before the 400, so
#: the client gets the 400 rather than a TCP reset (same reasoning as
#: `raster_chart_viewer.server`'s `_BODY_DRAIN_MAX_BYTES`, which is 10 MiB
#: for its larger caps; 4x this file's largest cap here).
_BODY_DRAIN_MAX_BYTES = 1024 * 1024

#: Caps `PUT /missions/{key}`'s request body -- collector and MI each
#: declare their own literal (module independence, no shared tuning
#: loader outside body-layer). 6x the one measured 16 MB real sample, a
#: first cut, not a tuned ceiling.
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
#: duration. Same shape as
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


def _reject_json_constants(token: str) -> None:
    """`json.loads`'s `parse_constant` hook: refuses the non-standard
    `NaN`/`Infinity`/`-Infinity` tokens Python otherwise accepts, so a
    non-finite number in an edit body takes the same 400 path as malformed
    JSON. Duplicated from `raster_chart_viewer.server` rather than shared,
    across the module-independence boundary."""
    raise ValueError(f"unexpected constant in JSON body: {token}")


def _finite_float(token: str) -> float:
    """`json.loads`'s `parse_float` hook: `parse_constant` alone misses an
    overflowing literal -- `json.loads("1e999")` is `inf` -- so every float
    is checked for being finite here too."""
    value = float(token)
    if not math.isfinite(value):
        raise ValueError(f"non-finite number in JSON body: {token}")
    return value


def _check_nav_edits(data: Any) -> None:
    """`PUT /missions/{key}/edits/nav`'s body, top level only (the server
    stores, the page owns the schema): an object whose `rows`
    and `recomputed` are arrays, `rows` within `_MAX_NAV_EDIT_WAYPOINTS`
    and `recomputed` within one more (it carries WP0 too). `ValueError`
    (caller's 400) otherwise."""
    if not isinstance(data, Mapping):
        raise ValueError("nav edits must be a JSON object")  # noqa: TRY004
    rows = data.get("rows")
    recomputed = data.get("recomputed")
    if not isinstance(rows, list) or not isinstance(recomputed, list):
        raise ValueError("nav edits need 'rows' and 'recomputed' arrays")  # noqa: TRY004
    if (
        len(rows) > _MAX_NAV_EDIT_WAYPOINTS
        or len(recomputed) > _MAX_NAV_EDIT_WAYPOINTS + 1
    ):
        raise ValueError(
            f"nav edits hold more than the {_MAX_NAV_EDIT_WAYPOINTS} waypoints "
            "a real route can ever need"
        )


def _since_from(query: str) -> int | None:
    """`?since=<revision>`: `None` when absent (always answer with the whole
    document), else a non-negative int; `ValueError` on anything else."""
    values = parse_qs(query).get("since")
    if not values:
        return None
    raw = values[0]
    if re.fullmatch(r"[0-9]{1,18}", raw) is None:
        raise ValueError(f"since must be a non-negative integer, got {raw!r}")
    return int(raw)


def _prior_free_text(previous: Any, text: str) -> FreeTextRead | None:
    """The stored model reading of `text`, when the last Send had the same
    text and the model answered; otherwise `None` (ask again)."""
    if not isinstance(previous, dict) or not text.strip():
        return None
    stored_input = previous.get("input")
    read = previous.get("free_text_read")
    if not isinstance(stored_input, dict) or not isinstance(read, dict):
        return None
    if stored_input.get("free_text") != text or read.get("status") != "read":
        return None
    entries = read.get("model_entries")
    refusals = read.get("model_refusals")
    if not isinstance(entries, dict) or not isinstance(refusals, list):
        return None
    return FreeTextRead(
        "read",
        {
            box: [e for e in items if isinstance(e, str)]
            for box, items in entries.items()
            if isinstance(box, str) and isinstance(items, list)
        },
        [r for r in refusals if isinstance(r, dict)],
    )


def _make_handler(
    store: ReadingStore,
    manager: RunManager,
    static_dir: Path,
    chart_viewer_url: str | None = None,
    body_layer_url: str | None = None,
) -> type[BaseHTTPRequestHandler]:
    resolved_static_dir = static_dir.resolve()
    # Mission keys whose lift-off body-layer has reported -- in
    # memory only; a service restart in flight would re-open Send, which
    # is harmless (body-layer stops reading the areas at lift-off).
    airborne: set[str] = set()

    class MissionInterpreterRequestHandler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            parsed = urlparse(self.path)
            path = parsed.path
            if path == _HEALTH_PATH:
                self._respond_json(200, {"ok": True})
                return
            bingo = _BINGO_RE.fullmatch(path)
            if bingo is not None:
                self._handle_bingo(bingo["key"], bingo["token"])
                return
            edits_match = _EDITS_RE.match(path)
            if edits_match is not None:
                self._handle_get_edits(edits_match, parsed.query)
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
            if path in HELP_PAGES:
                self._serve_help(path)
                return
            image_match = _BRIEF_IMAGE_RE.match(path)
            if image_match is not None:
                self._handle_get_brief_image(
                    image_match["key"], int(image_match["index"])
                )
                return
            self._serve_static(path)

        def do_DELETE(self) -> None:
            path = urlparse(self.path).path
            edits_match = _EDITS_RE.match(path)
            if edits_match is not None:
                self._handle_write_edits(edits_match, delete=True)
                return
            self._respond_json(404, {"error": f"not found: {path}"})

        def do_PUT(self) -> None:
            path = urlparse(self.path).path
            bingo = _BINGO_RE.fullmatch(path)
            if bingo is not None:
                self._handle_bingo(bingo["key"], bingo["token"], write=True)
                return
            # Before the bare `/missions/{key}` match below, which would
            # otherwise read `{key}/edits/...` as a malformed key.
            edits_match = _EDITS_RE.match(path)
            if edits_match is not None:
                self._handle_write_edits(edits_match, delete=False)
                return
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
            start_key = _key_from(path, _MISSIONS_PREFIX, _START_SUFFIX)
            if start_key is not None:
                self._handle_post_start(start_key)
                return
            airborne_key = _key_from(path, _MISSIONS_PREFIX, _AIRBORNE_SUFFIX)
            if airborne_key is not None:
                self._handle_post_airborne(airborne_key)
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
            draw_route_key = _key_from(path, _MISSIONS_PREFIX, _DRAW_ROUTE_SUFFIX)
            if draw_route_key is not None:
                self._handle_post_draw_route(draw_route_key)
                return
            draw_allied_key = _key_from(path, _MISSIONS_PREFIX, _DRAW_ALLIED_SUFFIX)
            if draw_allied_key is not None:
                self._handle_post_draw_allied(draw_allied_key)
                return
            draw_areas_key = _key_from(path, _MISSIONS_PREFIX, _DRAW_AREAS_SUFFIX)
            if draw_areas_key is not None:
                self._handle_post_draw_areas(draw_areas_key)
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
                    "radio_presets_hz": route_data.get("radio_presets_hz")
                    if route_data
                    else None,
                    "reading": store.load_reading(key),
                    "reason": manager.reason_of(key),
                },
            )

        def _handle_put_mission(self, key: str) -> None:
            if not is_valid_key(key):
                self._respond_json(400, {"error": f"not a valid mission key: {key!r}"})
                return
            ticket = manager.reserve_mission_start()
            manager.clear_for_rebuild(key)
            airborne.discard(key)
            data = self._read_body()
            if data is None:
                return

            if store.has_route(key):
                # Idempotent: PUT on a key with a stored route returns it
                # without overwriting the stored mission.
                self._respond_mission_start(
                    key, ticket, self._load_route_for_start(key)
                )
                return

            # No key/bytes hash check here -- see the module docstring's
            # `PUT /missions/{key}` entry: `key` is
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
            # The own side's briefing-image filenames,
            # read once here (a second, cheap `read_miz` pass) and stored
            # in `images.json` -- never re-parsed by `GET /brief/...`.
            store.save_images(key, read_briefing_images(store.miz_path(key)))
            self._respond_mission_start(key, ticket, store.load_route(key))

        def _handle_post_start(self, key: str) -> None:
            """`POST /missions/{key}/start`: the mission-start
            signal for a mission MI may already hold. Mirrors
            `_handle_put_mission`'s opening steps and stored-route branch;
            a `404` sends the caller on to `PUT` with the `.miz` bytes."""
            if not is_valid_key(key):
                self._respond_json(400, {"error": f"not a valid mission key: {key!r}"})
                return
            ticket = manager.reserve_mission_start()
            manager.clear_for_rebuild(key)
            airborne.discard(key)
            if not store.has_route(key):
                self._respond_json(404, {"error": f"no mission stored for key {key!r}"})
                return
            self._respond_mission_start(key, ticket, self._load_route_for_start(key))

        def _respond_mission_start(
            self, key: str, ticket: int, route: dict[str, Any] | None
        ) -> None:
            if route is None:
                self._respond_json(404, {"error": f"no mission stored for key {key!r}"})
                return
            # Clients can observe the current key/run as soon as the reply arrives.
            token = manager.activate_mission(key, ticket)
            if token is None:
                self._respond_json(
                    409, {"error": "a newer mission has already started"}
                )
                return
            self._respond_json(200, {**route, "briefing_run_token": token})
            try:
                manager.announce_mission_start(key)
            except (OSError, ValueError) as exc:
                logger.warning("Cannot announce mission start for %s: %s", key, exc)

        def _load_route_for_start(self, key: str) -> dict[str, Any] | None:
            route = store.load_route(key)
            if route is None or "radio_presets_hz" in route:
                return route
            try:
                path = store.miz_path(key)
                if not path.is_file():
                    return route
                presets = read_route(path).radio_presets_hz
                store.save_route_presets(key, presets)
            except _STORED_MISSION_ERRORS as exc:
                logger.warning(
                    "Cannot backfill cached radio presets for %s: %s", key, exc
                )
                return route
            route["radio_presets_hz"] = presets
            return route

        def _handle_bingo(self, key: str, token: str, *, write: bool = False) -> None:
            update = None
            if write:
                ok, body = self._read_json_body(256)
                if not ok:
                    return
                percent = body.get("percent") if isinstance(body, dict) else None
                if (
                    not isinstance(percent, (int, float))
                    or isinstance(percent, bool)
                    or not 0 <= percent <= 100
                ):
                    self._respond_json(400, {"error": "percent must be 0 to 100"})
                    return
                revision = body.get("revision") if isinstance(body, dict) else None
                if type(revision) is not int or revision < 0:
                    self._respond_json(
                        400, {"error": "revision must be a nonnegative integer"}
                    )
                    return
                current = manager.bingo_setting(key, token)
                if current is None:
                    self._respond_json(409, {"error": "briefing run has changed"})
                    return
                if current[1]["bingo_revision"] != revision:
                    self._respond_json(409, current[1])
                    return
                understanding = store.load_understanding(key)
                fuel = (
                    briefing_loaded_fuel_kg(understanding)
                    if understanding is not None
                    else None
                )
                if fuel is None or fuel <= 0:
                    self._respond_json(422, {"error": "loaded fuel is unavailable"})
                    return
                update = (revision, math.floor(percent / 100 * fuel + 0.5))
            setting = manager.bingo_setting(key, token, write=update)
            if setting is None:
                self._respond_json(409, {"error": "briefing run has changed"})
                return
            accepted, payload = setting
            self._respond_json(200 if accepted else 409, payload)

        def _handle_get_brief_current(self) -> None:
            key, run_id, run_token, bingo_kg, bingo_revision = (
                manager.current_briefing_run()
            )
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
            # `run_id` does not scope the pilot's edits -- they are per
            # mission key, server-side. The page uses it only to remove its
            # old `localStorage` entries.
            page["run_id"] = run_id
            page["briefing_run_token"] = run_token
            page["bingo_fuel_kg"] = bingo_kg
            page["bingo_revision"] = bingo_revision
            page["images"] = [
                {"index": index, "filename": name} for index, name in enumerate(images)
            ]
            # The questions box: the drawn rows to offer, and whether
            # Send is still open (ground only).
            try:
                page["area_questions"] = drawn_rows(store.miz_path(key))
            except _STORED_MISSION_ERRORS as exc:
                logger.warning(
                    "area questions for %s: mission unreadable: %s", key, exc
                )
                page["area_questions"] = {"drawn_areas": [], "drawn_lines": []}
            page["airborne"] = key in airborne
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
            # A crafted/corrupted briefing-image entry must not
            # decompress unbounded (`read_capped_zip_member`'s own
            # docstring has the live-confirmed finding on why checking
            # `ZipInfo.file_size` alone is not enough) nor escape as a raw
            # traceback -- `read_capped_zip_member` folds every
            # decompression-time failure and an oversized entry into
            # `MizParseError`, so this `except` adds that one type to
            # `FileNotFoundError`/`zipfile.BadZipFile` (the whole `.miz` itself missing or not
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

        def _serve_help(self, path: str) -> None:
            source = HELP_PAGES[path]
            command_map = source.suffix == ".html"
            try:
                data = (
                    source.read_bytes()
                    if command_map
                    else render_formation(source.read_text(encoding="utf-8"))
                )
            except FileNotFoundError:
                self._respond_json(404, {"error": "Help topic unavailable"})
                return
            except (OSError, UnicodeError):
                logger.exception("Could not read Help topic %s", path)
                self._respond_json(500, {"error": "Help topic unavailable"})
                return
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            if command_map:
                # The command map imports a CDN module. Isolate its origin even
                # when the document is opened directly instead of in the frame.
                self.send_header("Content-Security-Policy", "sandbox allow-scripts")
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
            # Body-layer sends this at lift-off; it means the same as
            # `/airborne`.
            if store.has_route(key):
                airborne.add(key)
            self._respond_json(200, {"ok": True})

        def _handle_post_airborne(self, key: str) -> None:
            """`POST /missions/{key}/airborne`: body-layer's
            lift-off edge. From here until the mission is started again
            (`PUT /missions/{key}`), the questions box refuses Send."""
            if not is_valid_key(key):
                self._respond_json(400, {"error": f"not a valid mission key: {key!r}"})
                return
            # Only a stored mission's key: a LAN scanner posting invented
            # keys must not grow this set.
            if store.has_route(key):
                airborne.add(key)
            self._respond_json(200, {"ok": True})

        def _handle_post_cancel(self, key: str) -> None:
            if not is_valid_key(key):
                self._respond_json(400, {"error": f"not a valid mission key: {key!r}"})
                return
            manager.cancel(key)
            self._respond_json(200, {"ok": True})

        def _handle_post_nav_recompute(self, key: str) -> None:
            """`POST /missions/{key}/nav-recompute`: stateless, lookup-only -- writes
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

        def _resolve_nav_request(
            self, key: str, what: str
        ) -> tuple[list[NavEditRow], str] | None:
            """The pilot's nav plan as `send-waypoints` and `draw-route`
            both take it: same body and same resolution as
            `nav-recompute`. Returns `(rows, theatre)`, or `None` having
            already sent the 400/404/503."""
            if not is_valid_key(key):
                self._respond_json(400, {"error": f"not a valid mission key: {key!r}"})
                return None
            route_data = store.load_route(key)
            if not route_data or not route_data.get("route"):
                self._respond_json(404, {"error": f"no stored route for key {key!r}"})
                return None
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
                return None

            raw_body = self._read_body()
            if raw_body is None:
                return None
            try:
                body = json.loads(raw_body)
            except json.JSONDecodeError as exc:
                self._respond_json(400, {"error": f"invalid JSON body: {exc}"})
                return None
            try:
                waypoints = _parse_nav_edit_waypoints(body)
            except ValueError as exc:
                self._respond_json(400, {"error": str(exc)})
                return None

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
                logger.warning("%s %s: world-model failed, %s", what, key, exc)
                self._respond_json(503, {"error": f"world-model unreachable: {exc}"})
                return None
            return rows, theatre

        def _handle_post_send_waypoints(self, key: str) -> None:
            """`POST /missions/{key}/send-waypoints`: the pilot's Send. Same body and same
            resolution as `nav-recompute`, then the whole list goes to
            body-layer (`waypoint_sender`). `503` with no `--body-layer-url`;
            any unresolved row -> `400`, nothing sent; body-layer failure ->
            `502`; success -> `200 {"ok": true, "count": n}`."""
            if body_layer_url is None:
                self._respond_json(
                    503, {"error": "no body-layer URL configured (--body-layer-url)"}
                )
                return
            resolved = self._resolve_nav_request(key, "send-waypoints")
            if resolved is None:
                return
            rows, _ = resolved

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

        def _handle_post_draw_route(self, key: str) -> None:
            """`POST /missions/{key}/draw-route`: the pilot's "Draw on map". Same body and resolution
            as `send-waypoints`, then a new published "FPL" HQ sheet on the
            chart viewer (`chart_route_sender`). `503` with no
            `--chart-viewer-url`; any unresolved row -> `400`, nothing
            drawn; viewer refusal/failure -> `502` with its reason;
            success -> `200 {"ok": true, "count": n, "sheet_id": id}`."""
            if chart_viewer_url is None:
                self._respond_json(
                    503,
                    {"error": "no chart viewer URL configured (--chart-viewer-url)"},
                )
                return
            resolved = self._resolve_nav_request(key, "draw-route")
            if resolved is None:
                return
            rows, theatre = resolved

            try:
                marks = rows_to_marks(rows)
            except ValueError as exc:
                logger.warning("draw-route %s: refused, %s", key, exc)
                self._respond_json(400, {"error": str(exc)})
                return

            try:
                sheet_id = draw_route(
                    chart_viewer_url, chart_mission_key(key), theatre, marks
                )
            except ChartRouteError as exc:
                logger.warning("draw-route %s: chart viewer failed, %s", key, exc)
                self._respond_json(502, {"error": f"chart viewer: {exc}"})
                return

            logger.info(
                "draw-route %s: %d waypoints drawn, %s", key, len(rows), sheet_id
            )
            self._respond_json(
                200, {"ok": True, "count": len(rows), "sheet_id": sheet_id}
            )

        def _handle_post_draw_allied(self, key: str) -> None:
            """`POST /missions/{key}/draw-allied`: Allied operations' "Draw
            on map". No body:
            positions come from the stored reading's briefing facts (the
            page JSON carries none), filtered to what the page lists. Up to
            two new published sheets, "allied flights" and "allied ground",
            in the own coalition's colour (black when neutral/unknown); a
            layer with nothing to draw is not created. `503` with no
            `--chart-viewer-url`; `404` no reading/theatre; `409` nothing to
            draw; `500` a non-finite stored position; `502` viewer failure
            with its reason (a layer already published stays); success
            `200 {"ok": true, "flights": n, "ground": m}`."""
            if chart_viewer_url is None:
                self._respond_json(
                    503,
                    {"error": "no chart viewer URL configured (--chart-viewer-url)"},
                )
                return
            if not is_valid_key(key):
                self._respond_json(400, {"error": f"not a valid mission key: {key!r}"})
                return
            understanding = store.load_understanding(key)
            theatre = (
                _theatre_from_understanding(understanding)
                if understanding is not None
                else None
            )
            if understanding is None or theatre is None:
                self._respond_json(
                    404,
                    {
                        "error": f"no reading for key {key!r} -- run a full reading first"
                    },
                )
                return
            facts_tagged = understanding.get("briefing_facts")
            facts = (
                facts_tagged.get("value") if isinstance(facts_tagged, Mapping) else None
            )
            if not isinstance(facts, Mapping):
                facts = {}
            color = coalition_color(facts.get("side"))
            try:
                layers = [
                    (
                        ALLIED_FLIGHTS_SHEET_NAME,
                        allied_flight_marks(facts.get("friendly_flights"), color),
                    ),
                    (
                        ALLIED_GROUND_SHEET_NAME,
                        allied_ground_marks(facts.get("friendly_ground"), color),
                    ),
                ]
            except ValueError as exc:
                logger.warning("draw-allied %s: refused, %s", key, exc)
                self._respond_json(500, {"error": str(exc)})
                return
            if not any(marks for _, marks in layers):
                self._respond_json(
                    409,
                    {
                        "error": "nothing to draw: no listed allied flight routes "
                        "or friendly ground"
                    },
                )
                return

            drawn: list[str] = []
            for name, marks in layers:
                if not marks:
                    continue
                try:
                    publish_sheet(
                        chart_viewer_url, chart_mission_key(key), theatre, name, marks
                    )
                except ChartRouteError as exc:
                    logger.warning("draw-allied %s: chart viewer failed, %s", key, exc)
                    already = f" ({', '.join(drawn)} already drawn)" if drawn else ""
                    self._respond_json(502, {"error": f"chart viewer: {exc}{already}"})
                    return
                drawn.append(name)

            flights, ground = (shape_count(marks) for _, marks in layers)
            logger.info(
                "draw-allied %s: %d flights, %d ground groups drawn",
                key,
                flights,
                ground,
            )
            self._respond_json(200, {"ok": True, "flights": flights, "ground": ground})

        def _handle_post_draw_areas(self, key: str) -> None:
            """`POST /missions/{key}/draw-areas`: the
            questions box's "Draw on map" -- the front and areas as last
            **sent** (the stored `edits/areas` picture, not what is typed
            but unsent), as a new "areas" sheet in the own coalition's
            colours. The only way the areas reach the map: drawing from the
            briefing always takes a button press. `503`
            with no viewer URL; `404` no reading/theatre; `409` nothing
            sent; `500` a stored non-finite point; `502` viewer failure;
            success `200 {"ok": true, "count": marks}`."""
            if chart_viewer_url is None:
                self._respond_json(
                    503,
                    {"error": "no chart viewer URL configured (--chart-viewer-url)"},
                )
                return
            if not is_valid_key(key):
                self._respond_json(400, {"error": f"not a valid mission key: {key!r}"})
                return
            understanding = store.load_understanding(key)
            theatre = (
                _theatre_from_understanding(understanding)
                if understanding is not None
                else None
            )
            if understanding is None or theatre is None:
                self._respond_json(
                    404,
                    {
                        "error": f"no reading for key {key!r} -- run a full reading first"
                    },
                )
                return
            facts_tagged = understanding.get("briefing_facts")
            facts = (
                facts_tagged.get("value") if isinstance(facts_tagged, Mapping) else None
            )
            color = coalition_color(
                facts.get("side") if isinstance(facts, Mapping) else None
            )
            try:
                _, stored = store.load_edits(key, "areas")
            except EditsFileError as exc:
                self._respond_json(500, {"error": str(exc)})
                return
            picture = stored.get("picture") if isinstance(stored, Mapping) else None
            try:
                marks = areas_marks(picture, color)
            except ValueError as exc:
                logger.warning("draw-areas %s: refused, %s", key, exc)
                self._respond_json(500, {"error": str(exc)})
                return
            if not marks:
                self._respond_json(
                    409, {"error": "nothing to draw: send a front or an area first"}
                )
                return
            try:
                publish_sheet(
                    chart_viewer_url,
                    chart_mission_key(key),
                    theatre,
                    AREAS_SHEET_NAME,
                    marks,
                )
            except ChartRouteError as exc:
                logger.warning("draw-areas %s: chart viewer failed, %s", key, exc)
                self._respond_json(502, {"error": f"chart viewer: {exc}"})
                return
            self._respond_json(200, {"ok": True, "count": len(marks)})

        # -- shared edit documents -----------------------------------------

        def _edits_target(
            self, match: re.Match[str], *, allow_section: bool
        ) -> tuple[str, EditDoc, str | None] | None:
            """Validates an `_EDITS_RE` match: `(key, doc, section_id)`, or
            `None` having already sent the 400/404. A section id is only
            meaningful on a brief write (one section per write); the
            reads and the nav document take none."""
            key = match["key"]
            doc: EditDoc = (
                "brief"
                if match["doc"] == "brief"
                else "areas"
                if match["doc"] == "areas"
                else "nav"
            )
            section = match["section"]
            if not is_valid_key(key):
                self._respond_json(400, {"error": f"not a valid mission key: {key!r}"})
                return None
            if section is not None and not (allow_section and doc == "brief"):
                self._respond_json(404, {"error": f"not found: {match.string}"})
                return None
            if section is None and allow_section and doc == "brief":
                self._respond_json(
                    404, {"error": "brief edits are written one section at a time"}
                )
                return None
            if section is not None and not is_valid_section_id(section):
                self._respond_json(
                    400, {"error": f"not a valid section id: {section!r}"}
                )
                return None
            return key, doc, section

        def _handle_get_edits(self, match: re.Match[str], query: str) -> None:
            """`GET /missions/{key}/edits/brief|nav[?since=n]` (A2):
            `{"revision": n}` alone when `since` equals the stored
            revision, else `{"revision": n, "edits": ...}`; a key nothing
            was ever written for answers `{"revision": 0, "edits": null}`
            and writes nothing."""
            target = self._edits_target(match, allow_section=False)
            if target is None:
                return
            key, doc, _ = target
            try:
                since = _since_from(query)
            except ValueError as exc:
                self._respond_json(400, {"error": str(exc)})
                return
            try:
                revision, edits = store.load_edits(key, doc)
            except EditsFileError as exc:
                logger.warning("edits %s for %s: %s", doc, key, exc)
                self._respond_json(500, {"error": str(exc)})
                return
            if since is not None and since == revision:
                self._respond_json(200, {"revision": revision})
                return
            self._respond_json(200, {"revision": revision, "edits": edits})

        def _handle_write_edits(self, match: re.Match[str], *, delete: bool) -> None:
            """`PUT`/`DELETE` of `/missions/{key}/edits/brief/{section_id}`
            (one section) or `/missions/{key}/edits/nav` (the whole
            plan). `DELETE` is the page's Reset. `200 {"revision": n}`.
            `404` for a key with no stored mission: the brief page exists
            only for one, and refusing the rest keeps a LAN peer from
            creating edit files under invented keys. Checked after the body is read,
            so the client gets the 404 rather than a reset."""
            target = self._edits_target(match, allow_section=True)
            if target is None:
                return
            key, doc, section = target
            value: Any = None
            if not delete:
                cap = (
                    _MAX_BRIEF_SECTION_BODY_BYTES
                    if doc == "brief"
                    else _MAX_AREAS_EDITS_BODY_BYTES
                    if doc == "areas"
                    else _MAX_NAV_EDITS_BODY_BYTES
                )
                ok, value = self._read_json_body(cap)
                if not ok:
                    return
                try:
                    if doc == "nav":
                        _check_nav_edits(value)
                    elif doc == "areas":
                        pass  # validated by `compile_areas` below
                    elif not isinstance(value, Mapping):
                        raise ValueError("a brief section's edit must be a JSON object")
                except ValueError as exc:
                    self._respond_json(400, {"error": str(exc)})
                    return
            if not store.has_route(key):
                self._respond_json(404, {"error": f"no mission stored for key {key!r}"})
                return
            if doc == "areas":
                self._write_areas(key, value)
                return
            try:
                if section is not None:
                    revision = store.save_brief_section(key, section, value)
                else:
                    revision = store.save_edits(key, "nav", value)
            except EditsFileError as exc:
                logger.warning("edits %s for %s: %s", doc, key, exc)
                self._respond_json(500, {"error": str(exc)})
                return
            except ValueError as exc:
                self._respond_json(400, {"error": str(exc)})
                return
            self._respond_json(200, {"revision": revision})

        def _write_areas(self, key: str, value: Any) -> None:
            """Send (or Reset, `value is None`) of the questions box:
            refused once airborne (`409`); a malformed document is `400`;
            otherwise the compiled document is stored and returned whole,
            refusals included, so the page shows them at once."""
            if key in airborne:
                self._respond_json(
                    409, {"error": "airborne: the areas can be sent on the ground only"}
                )
                return
            stored: Any = None
            if value is not None:
                try:
                    free_text = self._read_free_text(key, validate_areas(value))
                    stored = compile_areas(store.miz_path(key), value, free_text)
                    if key in airborne:
                        # Lift-off while the model was reading: body-layer
                        # has made its last fetch, so storing now would
                        # show areas Petrovich never got.
                        self._respond_json(
                            409,
                            {
                                "error": "airborne: the areas can be sent on the ground only"
                            },
                        )
                        return
                except AreasInputError as exc:
                    self._respond_json(400, {"error": str(exc)})
                    return
                except _STORED_MISSION_ERRORS as exc:
                    logger.warning("areas for %s: mission unreadable: %s", key, exc)
                    self._respond_json(500, {"error": f"mission unreadable: {exc}"})
                    return
            try:
                revision = store.save_edits(key, "areas", stored)
            except EditsFileError as exc:
                logger.warning("edits areas for %s: %s", key, exc)
                self._respond_json(500, {"error": str(exc)})
                return
            self._respond_json(200, {"revision": revision, "edits": stored})

        def _read_free_text(self, key: str, clean: dict[str, Any]) -> FreeTextRead:
            """The model's reading of the free-text box,
            reused from the stored document when the text is unchanged, so
            a re-Send does not wait for the model again."""
            text = clean["free_text"]
            try:
                _, previous = store.load_edits(key, "areas")
            except EditsFileError:
                previous = None
            prior = _prior_free_text(previous, text)
            return prior if prior is not None else manager.read_free_text(text)

        # -- plumbing -----------------------------------------------------

        def _read_json_body(self, max_bytes: int) -> tuple[bool, Any]:
            """`(True, value)`, or `(False, None)` having already sent the
            400: a missing, non-integer or over-`max_bytes`
            `Content-Length`, malformed JSON, or a `NaN`/`Infinity` token.
            An over-cap body up to `_BODY_DRAIN_MAX_BYTES` is read and
            dropped first (see that constant)."""
            raw_header = self.headers.get("Content-Length")
            try:
                length = int(raw_header) if raw_header is not None else -1
            except ValueError:
                length = -1
            if length < 0 or length > max_bytes:
                if 0 <= length <= _BODY_DRAIN_MAX_BYTES:
                    self.rfile.read(length)
                else:
                    self.close_connection = True
                self._respond_json(
                    400, {"error": f"Content-Length must be 0 to {max_bytes}"}
                )
                return False, None
            raw_body = self.rfile.read(length) if length > 0 else b""
            try:
                return True, json.loads(
                    raw_body,
                    parse_constant=_reject_json_constants,
                    parse_float=_finite_float,
                )
            except ValueError as exc:  # json.JSONDecodeError is a ValueError
                self._respond_json(400, {"error": f"invalid JSON body: {exc}"})
                return False, None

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
