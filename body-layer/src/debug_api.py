"""Body-layer half of the debug API -- a testing aid (DCS World video game
add-on; nothing here controls real hardware), exposed only when the command
line asks for it.

On only with `--debug-api`: a loopback HTTP server (`DEFAULT_PORT`) that
answers two reads and one write:

- `GET /debug/state` -- Petrovich's side of the flight: who has the
  controls, the mode, the desired heading/altitude/speed as `Export.lua`
  last reported them, the model time, refusal mode; `wingmen`, the
  running wingbrains (`WingbrainManager.view`).
- `GET /debug/said?since=<n>` -- every line the crew session printed
  (what he said, and the typed-surface replies), numbered and stamped
  with model time.
- `POST /debug/wingman` -- one wingman command (WB-3; `attack` WB-6)
  (`wingbrain.commands`, e.g. `{"kind": "fly", "heading_deg": 90,
  "number": 2}`), queued exactly as a `wingman.*` rule action queues it.
  The one write here: a command without speaking it on the radio (WB-4).
  `200` with the queue's answer (`ok`, or `ok: false` and a `reason`),
  `400` on a malformed command.

Petrovich's commands go in through his normal command path instead:
audio-adapter's `POST /debug/say` (same matcher, same queue as speech).
Control pulses and law settings are the collector's `/debug/*`.

Reads cross threads: the HTTP worker reads poll-thread-owned objects
without a lock. Each read is a single attribute fetch of an immutable
dataclass (or a `deque` copy under its own lock), so the worst case is a
state one poll old -- acceptable for a debug read, never for behaviour.
"""

from __future__ import annotations

import dataclasses
import json
import logging
import math
import threading
from collections import deque
from collections.abc import Callable
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, TextIO
from urllib.parse import parse_qs, urlparse

logger = logging.getLogger(__name__)

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 7803
SAID_MAX_LINES = 500


class SaidLog:
    """A `TextIO` stand-in for the crew session's `output`: passes every
    write through to `inner` unchanged and keeps each complete line,
    numbered and stamped with `now_sim()`, in a bounded ring."""

    def __init__(
        self,
        inner: TextIO,
        now_sim: Callable[[], float | None],
        max_lines: int = SAID_MAX_LINES,
    ) -> None:
        self._inner = inner
        self._now_sim = now_sim
        self._lock = threading.Lock()
        self._lines: deque[dict[str, Any]] = deque(maxlen=max_lines)
        self._partial = ""
        self._n = 0

    def write(self, text: str) -> int:
        written = self._inner.write(text)
        with self._lock:
            self._partial += text
            while "\n" in self._partial:
                line, self._partial = self._partial.split("\n", 1)
                if line.strip():
                    self._n += 1
                    self._lines.append(
                        {"n": self._n, "t_sim": self._now_sim(), "text": line}
                    )
        return written

    def flush(self) -> None:
        self._inner.flush()

    def since(self, n: int) -> list[dict[str, Any]]:
        with self._lock:
            return [entry for entry in self._lines if entry["n"] > n]


def _jsonable(value: object) -> object:
    if dataclasses.is_dataclass(value) and not isinstance(value, type):
        return {k: _jsonable(v) for k, v in dataclasses.asdict(value).items()}
    if isinstance(value, dict):
        return {str(k): _jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(v) for v in value]
    if isinstance(value, float) and not math.isfinite(value):
        return None
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    return repr(value)


class DebugStateServer:
    """Owns the loopback debug server. `state` builds `/debug/state`'s body
    on each request; `said` serves `/debug/said`."""

    def __init__(
        self,
        state: Callable[[], dict[str, object]],
        said: SaidLog,
        host: str = DEFAULT_HOST,
        port: int = DEFAULT_PORT,
        wingman: Callable[[dict[str, object]], dict[str, object]] | None = None,
    ) -> None:
        self._state = state
        self._said = said
        self._wingman = wingman
        self._host = host
        self._port = port
        self._httpd: ThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None

    @property
    def port(self) -> int:
        if self._httpd is None:
            raise RuntimeError("call open() before reading port")
        return int(self._httpd.server_address[1])

    def open(self) -> None:
        state, said, wingman = self._state, self._said, self._wingman

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self) -> None:
                parsed = urlparse(self.path)
                if parsed.path != "/debug/wingman" or wingman is None:
                    self._respond(404, {"error": f"not found: {parsed.path}"})
                    return
                length = int(self.headers.get("Content-Length", "0") or "0")
                try:
                    data = json.loads(self.rfile.read(length).decode("utf-8"))
                except (json.JSONDecodeError, UnicodeDecodeError):
                    self._respond(400, {"error": "body must be valid JSON"})
                    return
                if not isinstance(data, dict):
                    self._respond(400, {"error": "body must be a JSON object"})
                    return
                try:
                    self._respond(200, wingman(data))
                except ValueError as exc:
                    self._respond(400, {"error": str(exc)})

            def do_GET(self) -> None:
                parsed = urlparse(self.path)
                if parsed.path == "/debug/state":
                    try:
                        body = _jsonable(state())
                    except Exception as exc:  # noqa: BLE001 -- a debug read, never fatal
                        self._respond(500, {"error": repr(exc)})
                        return
                    self._respond(200, body)
                    return
                if parsed.path == "/debug/said":
                    raw = parse_qs(parsed.query).get("since", ["0"])[-1]
                    try:
                        since = int(raw)
                    except ValueError:
                        self._respond(400, {"error": "'since' must be a whole number"})
                        return
                    self._respond(200, {"said": said.since(since)})
                    return
                self._respond(404, {"error": f"not found: {parsed.path}"})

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
        logger.info("debug API listening on %s:%d", self._host, self.port)

    def close(self) -> None:
        if self._httpd is not None:
            self._httpd.shutdown()
            self._httpd.server_close()
            self._httpd = None
        if self._thread is not None:
            self._thread.join(timeout=5)
            self._thread = None
