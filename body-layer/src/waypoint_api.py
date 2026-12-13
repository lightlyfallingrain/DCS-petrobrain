"""Video game add-on context: Petrobrain is a hobby add-on for the DCS World
flight-simulation video game; nothing here touches real hardware.

The waypoint listener -- mission-interpreter POSTs the pilot's route here and
believes the reply. Two write routes, no reads:

- `DELETE /waypoints` -- empty the list (`belief.waypoints.WaypointList.
  clear`), answering `{"ok": true, "count": 0}`.
- `POST /waypoints` -- replace the whole list with a JSON batch
  (`belief.waypoints.parse_waypoint_batch` then `WaypointList.set_all`),
  answering `{"ok": true, "count": n}`.

The only writer is mission-interpreter's Send (`plans/waypoints/plan.md`):
the pilot presses the button, the mission interpreter sends delete-all then
set-all, and nothing else ever writes. Bad input never changes the list --
every parse failure is answered 400 before `set_all` is reached.

The caller chooses the bind address; nothing here defaults to a LAN
interface. `on_change` is how the poll thread learns a batch arrived
(a generation and a count, not a poll), mirroring the debug API's own
"callback set once at construction" shape.
"""

from __future__ import annotations

import json
import logging
import threading
from collections.abc import Callable
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

from belief.waypoints import WaypointList, parse_waypoint_batch

logger = logging.getLogger(__name__)

#: Mission-interpreter's side of this LAN protocol; its own config names the
#: port, so this is only the default a caller may override.
DEFAULT_PORT = 7805

#: A mission's waypoint batch is a few hundred bytes; a megabyte is already
#: far past anything real, so a larger `Content-Length` is refused unread.
MAX_BODY_BYTES = 1_000_000

_PATH = "/waypoints"


class WaypointApiServer:
    """Owns the waypoint listener. `on_change(op, generation, count)` runs
    after a successful change with `op` `"delete"` or `"set"`, outside the
    list's lock; an exception from it is logged and never changes the
    response the sender already gets."""

    def __init__(
        self,
        waypoints: WaypointList,
        host: str,
        port: int = DEFAULT_PORT,
        on_change: Callable[[str, int, int], None] | None = None,
    ) -> None:
        self._waypoints = waypoints
        self._host = host
        self._port = port
        self._on_change = on_change
        self._httpd: ThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None

    @property
    def port(self) -> int:
        if self._httpd is None:
            raise RuntimeError("call open() before reading port")
        return int(self._httpd.server_address[1])

    def open(self) -> None:
        waypoints, on_change = self._waypoints, self._on_change

        def _changed(op: str, generation: int, count: int) -> None:
            if on_change is None:
                return
            try:
                on_change(op, generation, count)
            except Exception:  # a listener callback is not this request's business
                logger.exception("waypoint API on_change failed for %s", op)

        class Handler(BaseHTTPRequestHandler):
            def do_DELETE(self) -> None:
                if urlparse(self.path).path != _PATH:
                    self._respond(404, {"error": f"not found: {self.path}"})
                    return
                generation = waypoints.clear()
                _changed("delete", generation, 0)
                self._respond(200, {"ok": True, "count": 0})

            def do_POST(self) -> None:
                if urlparse(self.path).path != _PATH:
                    self._respond(404, {"error": f"not found: {self.path}"})
                    return
                raw_length = self.headers.get("Content-Length")
                try:
                    length = int(raw_length) if raw_length is not None else -1
                except ValueError:
                    length = -1
                if length < 0:
                    self._respond(411, {"error": "Content-Length required"})
                    return
                if length > MAX_BODY_BYTES:
                    self._respond(413, {"error": f"body over {MAX_BODY_BYTES} bytes"})
                    return
                body = self.rfile.read(length)
                try:
                    text = body.decode("utf-8")
                except UnicodeDecodeError:
                    self._respond(400, {"error": "body is not UTF-8"})
                    return
                try:
                    raw = json.loads(text)
                except ValueError as exc:
                    self._respond(400, {"error": f"invalid JSON: {exc}"})
                    return
                try:
                    points = parse_waypoint_batch(raw)
                except ValueError as exc:
                    self._respond(400, {"error": str(exc)})
                    return
                generation = waypoints.set_all(points)
                _changed("set", generation, len(points))
                self._respond(200, {"ok": True, "count": len(points)})

            def _respond(self, status: int, body: object) -> None:
                payload = json.dumps(body).encode("utf-8")
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

            def log_message(self, format: str, *args: object) -> None:
                logger.debug("%s - %s", self.address_string(), format % args)

        self._httpd = ThreadingHTTPServer((self._host, self._port), Handler)
        self._thread = threading.Thread(target=self._httpd.serve_forever, daemon=True)
        self._thread.start()
        logger.info("waypoint API listening on %s:%d", self._host, self.port)

    def close(self) -> None:
        if self._httpd is not None:
            self._httpd.shutdown()
            self._httpd.server_close()
            self._httpd = None
        if self._thread is not None:
            self._thread.join(timeout=5)
            self._thread = None
