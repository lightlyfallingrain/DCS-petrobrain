"""`collector.playback_events.PlaybackEventSender` against a real loopback
HTTP server (`plans/ac-b6-playback-stopped/plan.md`)."""

from __future__ import annotations

import json
import threading
import time
from collections.abc import Callable, Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from collector.playback_events import PLAYBACK_EVENTS_PATH, PlaybackEventSender


def _wait_until(predicate: Callable[[], bool], timeout: float = 2.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(0.01)
    return False


class _Receiver:
    def __init__(self) -> None:
        self.received: list[tuple[str, dict[str, str]]] = []
        received = self.received

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self) -> None:
                length = int(self.headers.get("Content-Length", "0"))
                received.append((self.path, json.loads(self.rfile.read(length))))
                self.send_response(200)
                self.send_header("Content-Length", "0")
                self.end_headers()

            def log_message(self, format: str, *args: object) -> None:
                pass

        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.httpd.server_address[1]}{PLAYBACK_EVENTS_PATH}"

    def close(self) -> None:
        self.httpd.shutdown()
        self.httpd.server_close()


@pytest.fixture
def receiver() -> Iterator[_Receiver]:
    r = _Receiver()
    yield r
    r.close()


def test_events_arrive_in_order(receiver: _Receiver) -> None:
    sender = PlaybackEventSender(receiver.url)
    sender.open()
    try:
        sender.emit("b", "dropped", "preempted")
        sender.emit("a", "interrupted", "cut")
        sender.emit("u", "finished", "played")
        assert _wait_until(lambda: len(receiver.received) == 3)
    finally:
        sender.close()
    assert [path for path, _ in receiver.received] == [PLAYBACK_EVENTS_PATH] * 3
    assert [body for _, body in receiver.received] == [
        {"correlation_id": "b", "outcome": "dropped", "reason": "preempted"},
        {"correlation_id": "a", "outcome": "interrupted", "reason": "cut"},
        {"correlation_id": "u", "outcome": "finished", "reason": "played"},
    ]


def test_an_unreachable_peer_never_blocks_emit() -> None:
    sender = PlaybackEventSender("http://127.0.0.1:9/playback/events", timeout_s=0.2)
    sender.open()
    try:
        start = time.monotonic()
        for _ in range(200):
            sender.emit("a", "finished", "played")
        assert time.monotonic() - start < 0.5
    finally:
        sender.close()
