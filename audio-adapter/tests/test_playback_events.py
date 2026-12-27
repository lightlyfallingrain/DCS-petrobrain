"""`POST /playback/events` and `body_events.BodyEventPusher`: the relay of
each spoken line's end from the collector to body-layer
(`plans/ac-b6-playback-stopped/plan.md`). Real loopback HTTP both sides."""

from __future__ import annotations

import json
import threading
import time
import urllib.error
import urllib.request
from collections.abc import Callable, Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from body_events import BODY_EVENTS_PATH, BodyEventPusher, validate_playback_event
from server import TTSAdapterServer
from transcript_queue import TranscriptEvent, TranscriptQueue


def _wait_until(predicate: Callable[[], bool], timeout: float = 2.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(0.01)
    return False


class _Engine:
    def synthesize(self, text: str) -> bytes:
        return b"WAV"


class _Sink:
    def deliver(
        self, audio: bytes, urgent: bool, correlation_id: str | None = None
    ) -> None:
        pass

    def interrupt(self) -> None:
        pass


class _BodyReceiver:
    """Stands in for body-layer's `POST /audio/events` listener."""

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
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    @property
    def base_url(self) -> str:
        return f"http://127.0.0.1:{self.httpd.server_address[1]}"

    def close(self) -> None:
        self.httpd.shutdown()
        self.httpd.server_close()


@pytest.fixture
def body() -> Iterator[_BodyReceiver]:
    receiver = _BodyReceiver()
    yield receiver
    receiver.close()


def _serve(
    sink: Callable[[str, str, str], None] | None,
) -> tuple[TTSAdapterServer, threading.Thread]:
    server = TTSAdapterServer(
        _Engine(), _Sink(), host="127.0.0.1", port=0, playback_event_sink=sink
    )
    server.open()
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, thread


def _post(port: int, body: object) -> int:
    request = urllib.request.Request(
        f"http://127.0.0.1:{port}/playback/events",
        data=json.dumps(body).encode("utf-8"),
        method="POST",
    )
    try:
        with urllib.request.urlopen(request) as response:
            return int(response.status)
    except urllib.error.HTTPError as exc:
        return exc.code


def test_collector_event_is_relayed_to_body_layer(body: _BodyReceiver) -> None:
    pusher = BodyEventPusher(body.base_url)
    pusher.open()
    server, thread = _serve(pusher.push_playback)
    try:
        for event in (
            {"correlation_id": "b", "outcome": "dropped", "reason": "preempted"},
            {"correlation_id": "a", "outcome": "interrupted", "reason": "cut"},
            {"correlation_id": "u", "outcome": "finished", "reason": "played"},
        ):
            assert _post(server.port, event) == 200
        assert _wait_until(lambda: len(body.received) == 3)
    finally:
        server.close()
        thread.join(timeout=5)
        pusher.close()
    assert [path for path, _ in body.received] == [BODY_EVENTS_PATH] * 3
    assert [e["correlation_id"] for _, e in body.received] == ["b", "a", "u"]
    assert body.received[2][1] == {
        "type": "playback",
        "correlation_id": "u",
        "outcome": "finished",
        "reason": "played",
    }


def test_event_without_a_relay_is_accepted_and_discarded() -> None:
    server, thread = _serve(None)
    try:
        status = _post(
            server.port,
            {"correlation_id": "a", "outcome": "finished", "reason": "played"},
        )
    finally:
        server.close()
        thread.join(timeout=5)
    assert status == 200


@pytest.mark.parametrize(
    "body",
    [
        [],
        {"correlation_id": "a", "outcome": "finished"},
        {"correlation_id": "", "outcome": "finished", "reason": "played"},
        {"correlation_id": "x" * 129, "outcome": "finished", "reason": "played"},
        {"correlation_id": "a", "outcome": "exploded", "reason": "played"},
        {"correlation_id": "a", "outcome": "finished", "reason": "cut"},
        {"correlation_id": "a", "outcome": "finished", "reason": "played", "x": 1},
    ],
)
def test_malformed_events_are_refused(body: object) -> None:
    seen: list[tuple[str, str, str]] = []
    server, thread = _serve(lambda c, o, r: seen.append((c, o, r)))
    try:
        status = _post(server.port, body)
    finally:
        server.close()
        thread.join(timeout=5)
    assert status == 400
    assert seen == []


def test_oversized_body_is_refused_unread() -> None:
    server, thread = _serve(None)
    try:
        status = _post(
            server.port,
            {"correlation_id": "a", "outcome": "finished", "reason": "p" * 5000},
        )
    finally:
        server.close()
        thread.join(timeout=5)
    assert status == 400


def test_validator_accepts_every_documented_pair() -> None:
    for outcome, reasons in (
        ("finished", ["played"]),
        ("interrupted", ["cut"]),
        (
            "dropped",
            [
                "preempted",
                "stopped",
                "gate_closed",
                "queue_overflow",
                "play_failed",
                "write_failed",
            ],
        ),
    ):
        for reason in reasons:
            event, error = validate_playback_event(
                {"correlation_id": "a", "outcome": outcome, "reason": reason}
            )
            assert error is None and event is not None


def test_unreachable_body_layer_never_blocks() -> None:
    pusher = BodyEventPusher("http://127.0.0.1:9", timeout_s=0.2)
    pusher.open()
    try:
        start = time.monotonic()
        for _ in range(200):
            pusher.push_playback("a", "finished", "played")
        assert time.monotonic() - start < 0.5
    finally:
        pusher.close()


# -- transcript push ([[AA-B10]]) --------------------------------------------


def _transcript_event(text: str) -> TranscriptEvent:
    return TranscriptEvent(
        transcript=text,
        confidence=0.9,
        token="report",
        match_ratio=1.0,
        verb_anchored=True,
        ambiguous=False,
        t_wall=1.0,
        correlation_id="c1",
    )


def test_transcript_is_pushed_not_queued(body: _BodyReceiver) -> None:
    pusher = BodyEventPusher(body.base_url)
    pusher.open()
    queue = TranscriptQueue(pusher=pusher.push_transcript)
    try:
        queue.push(_transcript_event("report"))
        assert _wait_until(lambda: len(body.received) == 1)
    finally:
        pusher.close()
    _, row = body.received[0]
    assert row["type"] == "transcript"
    assert row["transcript"] == "report"
    assert row["correlation_id"] == "c1"
    assert queue.drain_all() == []


def test_failed_transcript_push_falls_back_to_the_poll() -> None:
    pusher = BodyEventPusher("http://127.0.0.1:9", timeout_s=0.2)
    pusher.open()
    queue = TranscriptQueue(pusher=pusher.push_transcript)
    drained: list[TranscriptEvent] = []
    try:
        queue.push(_transcript_event("report"))
        assert _wait_until(lambda: bool(drained.extend(queue.drain_all()) or drained))
    finally:
        pusher.close()
    assert [e.transcript for e in drained] == ["report"]


def test_without_a_pusher_transcripts_queue_for_the_poll() -> None:
    queue = TranscriptQueue()
    queue.push(_transcript_event("report"))
    assert [e.transcript for e in queue.drain_all()] == ["report"]
