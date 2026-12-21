"""`POST /debug/say` (debug API, testing aid, 2026-12-04; DCS World video
game add-on): typed text through the real command matcher onto the
transcript queue, as if spoken, only with `debug_api=True`."""

from __future__ import annotations

import json
import threading
import urllib.error
import urllib.request
from collections.abc import Iterator

import pytest

from server import TTSAdapterServer
from transcript_queue import TranscriptQueue


class _FakeTTSEngine:
    def synthesize(self, text: str) -> bytes:
        return b"FAKE-WAV-BYTES"


class _NullSink:
    def deliver(
        self, audio: bytes, urgent: bool, correlation_id: str | None = None
    ) -> None:
        pass

    def interrupt(self) -> None:
        pass


def _start(
    debug_api: bool,
) -> tuple[TTSAdapterServer, TranscriptQueue, threading.Thread]:
    queue = TranscriptQueue()
    server = TTSAdapterServer(
        _FakeTTSEngine(),
        _NullSink(),
        host="127.0.0.1",
        port=0,
        transcript_queue=queue,
        debug_api=debug_api,
    )
    server.open()
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, queue, thread


@pytest.fixture
def on() -> Iterator[tuple[TTSAdapterServer, TranscriptQueue]]:
    server, queue, thread = _start(True)
    try:
        yield server, queue
    finally:
        server.close()
        thread.join(timeout=5)


def _post(server: TTSAdapterServer, body: object) -> tuple[int, dict[str, object]]:
    request = urllib.request.Request(
        f"http://127.0.0.1:{server.port}/debug/say",
        data=json.dumps(body).encode("utf-8"),
        method="POST",
    )
    try:
        with urllib.request.urlopen(request) as resp:
            return resp.status, json.loads(resp.read())
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read())


def test_say_matches_and_queues_like_speech(
    on: tuple[TTSAdapterServer, TranscriptQueue],
) -> None:
    server, queue = on
    status, body = _post(server, {"text": "  watch nearest "})
    assert status == 200
    assert body["queued"] == "watch nearest"
    events = queue.drain_all()
    assert len(events) == 1
    assert events[0].transcript == "watch nearest"
    assert events[0].confidence == 1.0
    assert events[0].token == body["token"]
    assert events[0].token is not None


def test_say_rejects_bad_text(on: tuple[TTSAdapterServer, TranscriptQueue]) -> None:
    server, queue = on
    assert _post(server, {"text": ""})[0] == 400
    assert _post(server, {"text": 5})[0] == 400
    assert _post(server, {"text": "x" * 201})[0] == 400
    assert queue.drain_all() == []


def test_say_absent_without_debug_api() -> None:
    server, queue, thread = _start(False)
    try:
        assert _post(server, {"text": "watch nearest"})[0] == 404
        assert queue.drain_all() == []
    finally:
        server.close()
        thread.join(timeout=5)
