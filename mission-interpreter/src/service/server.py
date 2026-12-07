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

**No `DELETE`, no listing route** -- nothing in the plan's Stage 2
description calls for either, and this service has no multi-tenant
cleanup story yet (readings simply accumulate under `--readings-dir`,
same as the plan's own "third-party missions never near version
control" framing, not a cache this process manages the lifetime of)."""

from __future__ import annotations

import json
import logging
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from types import TracebackType
from typing import Any, Self
from urllib.parse import urlparse

from runtime.route_read import RouteRead, read_route
from service.runs import BAD_MISSION_FILE_EXCEPTIONS, RunManager
from service.store import ReadingStore, is_valid_key

logger = logging.getLogger(__name__)

#: Loopback by default -- mirrors `brain-layer/src/server.py`'s own
#: reasoning: U3 runs this service in its own Mac terminal tab, same box
#: as body-layer unless the user says otherwise (`--host 0.0.0.0` then).
DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 7802

_HEALTH_PATH = "/health"
_MISSIONS_PREFIX = "/missions/"
_READINGS_PREFIX = "/readings/"
_FULL_SUFFIX = "/full"
_FINISH_SUFFIX = "/finish-without-answers"
_CANCEL_SUFFIX = "/cancel"

#: Caps `PUT /missions/{key}`'s request body -- collector and MI each
#: declare their own literal (module independence, no shared tuning
#: loader outside body-layer). 6x the one measured 16 MB real sample
#: (plan's "Constants checked" section), a first cut, not a tuned ceiling.
MAX_MIZ_BODY_BYTES = 100 * 1024 * 1024


def _key_from(path: str, prefix: str, suffix: str = "") -> str | None:
    """Extracts the `{key}` segment from `prefix{key}suffix`, or `None` if
    `path` doesn't have that shape (including an empty or malformed key --
    `is_valid_key` is the caller's job, this only extracts the substring)."""
    if not path.startswith(prefix) or not path.endswith(suffix):
        return None
    key = path[len(prefix) : len(path) - len(suffix)] if suffix else path[len(prefix) :]
    return key or None


def _make_handler(
    store: ReadingStore, manager: RunManager
) -> type[BaseHTTPRequestHandler]:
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
            self._respond_json(404, {"error": f"not found: {path}"})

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
            self._respond_json(200, store.load_route(key))
            manager.announce_mission_start(key)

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
    ) -> None:
        self._store = store
        self._manager = manager
        self._host = host
        self._port = port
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
            (self._host, self._port), _make_handler(self._store, self._manager)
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
