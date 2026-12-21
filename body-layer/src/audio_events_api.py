"""Video game add-on context: Petrobrain is a hobby add-on for the DCS World
flight-simulation video game; nothing here touches real hardware.

The audio-event listener -- audio-adapter POSTs events from the audio path
here (`plans/ac-b6-playback-stopped/plan.md`). One route:

- `POST /audio/events` -- one JSON event. Today one `type`, `"playback"`:
  `{"type", "correlation_id", "outcome", "reason"}`, the end of one spoken
  line. Answered `{"ok": true}`; anything malformed is answered 400 and
  never reaches the inbox.

Events land in an `AudioEventInbox` with their receipt `time.monotonic()`.
The poll thread drains it each tick (`CrewConsole.drain_speech_results`) and
maps each receipt onto sim time, so nothing here touches crew state. The
caller chooses the bind address; nothing defaults to a LAN interface. Shape
mirrors `waypoint_api.py`.
"""

from __future__ import annotations

import json
import logging
import threading
import time
from collections import deque
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Final
from urllib.parse import urlparse

logger = logging.getLogger(__name__)

#: audio-adapter's `--body-layer-url` names it; this is only the default.
DEFAULT_PORT: Final = 7806

_PATH: Final = "/audio/events"

#: One small JSON object; anything larger is refused unread.
MAX_BODY_BYTES: Final = 4096

#: Outcome -> reasons allowed with it; the collector's
#: `collector.playback_events.OUTCOME_REASONS`, restated (module
#: independence).
OUTCOME_REASONS: Final[dict[str, frozenset[str]]] = {
    "finished": frozenset({"played"}),
    "interrupted": frozenset({"cut"}),
    "dropped": frozenset(
        {
            "preempted",
            "stopped",
            "gate_closed",
            "queue_overflow",
            "play_failed",
            "write_failed",
        }
    ),
}

#: Insurance: one event per spoken line, drained every poll.
_MAX_INBOX_LEN: Final = 256


@dataclass(frozen=True, slots=True)
class PlaybackEvent:
    correlation_id: str
    outcome: str
    reason: str
    #: `time.monotonic()` when this process received it.
    received_mono: float


def parse_audio_event(raw: object) -> tuple[PlaybackEvent | None, str | None]:
    """`(event, error)`, exactly one `None`. The receipt time is filled in
    by the caller (`received_mono` here is 0.0)."""
    if not isinstance(raw, dict):
        return None, "body must be a JSON object"
    if raw.get("type") != "playback":
        return None, f"unknown event type: {raw.get('type')!r}"
    if set(raw) != {"type", "correlation_id", "outcome", "reason"}:
        return (
            None,
            "playback event needs exactly type, correlation_id, outcome, reason",
        )
    correlation_id, outcome, reason = (
        raw["correlation_id"],
        raw["outcome"],
        raw["reason"],
    )
    if not isinstance(correlation_id, str) or not 0 < len(correlation_id) <= 128:
        return None, "'correlation_id' must be a string of 1 to 128 characters"
    if not isinstance(outcome, str) or outcome not in OUTCOME_REASONS:
        return None, f"unknown 'outcome': {outcome!r}"
    if not isinstance(reason, str) or reason not in OUTCOME_REASONS[outcome]:
        return None, f"'reason' {reason!r} not allowed with outcome {outcome!r}"
    return PlaybackEvent(correlation_id, outcome, reason, 0.0), None


class AudioEventInbox:
    """Thread-safe, bounded (drop-oldest) hand-off from the listener thread
    to the poll thread."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._events: deque[PlaybackEvent] = deque(maxlen=_MAX_INBOX_LEN)

    def put(self, event: PlaybackEvent) -> None:
        with self._lock:
            self._events.append(event)

    def drain(self) -> list[PlaybackEvent]:
        with self._lock:
            drained = list(self._events)
            self._events.clear()
            return drained


class AudioEventsApiServer:
    """Owns the listener; `open()` binds and starts its daemon thread."""

    def __init__(
        self, inbox: AudioEventInbox, host: str, port: int = DEFAULT_PORT
    ) -> None:
        self._inbox = inbox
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
        inbox = self._inbox

        class Handler(BaseHTTPRequestHandler):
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
                received_mono = time.monotonic()
                try:
                    raw = json.loads(self.rfile.read(length).decode("utf-8"))
                except (UnicodeDecodeError, ValueError) as exc:
                    self._respond(400, {"error": f"invalid JSON: {exc}"})
                    return
                event, error = parse_audio_event(raw)
                if event is None:
                    self._respond(400, {"error": error})
                    return
                inbox.put(
                    PlaybackEvent(
                        event.correlation_id, event.outcome, event.reason, received_mono
                    )
                )
                self._respond(200, {"ok": True})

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

    def close(self) -> None:
        if self._httpd is not None:
            self._httpd.shutdown()
            self._httpd.server_close()
            self._httpd = None
