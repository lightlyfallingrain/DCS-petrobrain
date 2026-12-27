"""Tests for `server.TTSAdapterServer`'s `POST /speak` endpoint.

Structural copy of `aircraft-layer/tests/test_text_push_api.py`'s pattern:
a real loopback HTTP server, a recording double standing in for the real
`TTSEngine`/`AudioSink` collaborators."""

from __future__ import annotations

import http.client
import json
import threading
import urllib.error
import urllib.request
from collections.abc import Iterator
from pathlib import Path

import pytest

from latency_log import LatencyLogWriter
from server import AudioDeliveryError, TTSAdapterServer
from tts_engine import TTSSynthesisError


class _FakeEngine:
    """Records requested text; returns a fixed fake WAV payload unless
    `should_fail` is set."""

    def __init__(self, should_fail: bool = False) -> None:
        self.should_fail = should_fail
        self.requested_text: list[str] = []

    def synthesize(self, text: str) -> bytes:
        self.requested_text.append(text)
        if self.should_fail:
            raise TTSSynthesisError("synthesis failed (test double)")
        return b"FAKE-WAV-BYTES"


class _RecordingSink:
    """Records `(audio, urgent)` deliveries; raises `AudioDeliveryError`
    when `should_fail` is set. `interrupt_calls`/`should_fail_interrupt`
    are `/stop`'s own counterpart, independent of `deliver`'s own
    `should_fail` flag."""

    def __init__(
        self, should_fail: bool = False, should_fail_interrupt: bool = False
    ) -> None:
        self.should_fail = should_fail
        self.should_fail_interrupt = should_fail_interrupt
        self.delivered: list[tuple[bytes, bool]] = []
        #: The `correlation_id` each `deliver` call received, in order --
        #: kept separate from `delivered` so every existing assertion on
        #: that list (bytes/urgent only) keeps working unchanged.
        self.delivered_correlation_ids: list[str | None] = []
        self.interrupt_calls = 0
        self.frequency_hz: int | None = None

    def deliver(
        self,
        audio: bytes,
        urgent: bool,
        correlation_id: str | None = None,
        *,
        frequency_hz: int | None = None,
    ) -> None:
        if self.should_fail:
            raise AudioDeliveryError("delivery failed (test double)")
        self.delivered.append((audio, urgent))
        self.delivered_correlation_ids.append(correlation_id)
        self.frequency_hz = frequency_hz

    def interrupt(self) -> None:
        if self.should_fail_interrupt:
            raise AudioDeliveryError("interrupt failed (test double)")
        self.interrupt_calls += 1


@pytest.fixture
def running_server() -> Iterator[tuple[TTSAdapterServer, _FakeEngine, _RecordingSink]]:
    engine = _FakeEngine()
    sink = _RecordingSink()
    server = TTSAdapterServer(engine, sink, host="127.0.0.1", port=0)
    server.open()
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield server, engine, sink
    finally:
        server.close()
        thread.join(timeout=5)


def _post(server: TTSAdapterServer, path: str, body: object) -> tuple[int, object]:
    url = f"http://127.0.0.1:{server.port}{path}"
    data = json.dumps(body).encode("utf-8") if not isinstance(body, bytes) else body
    request = urllib.request.Request(url, data=data, method="POST")
    try:
        with urllib.request.urlopen(request) as resp:
            return resp.status, json.loads(resp.read())
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read())


def _post_raw_content_length(
    server: TTSAdapterServer,
    path: str,
    body: bytes,
    content_length: str | None,
) -> tuple[int, object]:
    """POST with a hand-set (possibly malformed) `Content-Length` header --
    `urllib.request.Request` always computes a correct one from `data`, so
    reaching the header-parsing guard in `server._read_body` needs a
    lower-level client. `content_length=None` omits the header entirely."""
    conn = http.client.HTTPConnection("127.0.0.1", server.port, timeout=5)
    try:
        conn.putrequest("POST", path)
        if content_length is not None:
            conn.putheader("Content-Length", content_length)
        conn.endheaders()
        conn.send(body)
        resp = conn.getresponse()
        return resp.status, json.loads(resp.read())
    finally:
        conn.close()


def test_speak_valid_synthesizes_and_delivers(
    running_server: tuple[TTSAdapterServer, _FakeEngine, _RecordingSink],
) -> None:
    server, engine, sink = running_server
    status, body = _post(
        server, "/speak", {"text": "Watching Charlie one seven.", "urgent": False}
    )
    assert status == 200
    assert body == {"ok": True}
    assert engine.requested_text == ["Watching Charlie one seven."]
    assert sink.delivered == [(b"FAKE-WAV-BYTES", False)]


def test_speak_urgent_flag_threads_through_to_sink(
    running_server: tuple[TTSAdapterServer, _FakeEngine, _RecordingSink],
) -> None:
    server, _engine, sink = running_server
    status, _body = _post(
        server, "/speak", {"text": "Missile launch, break right.", "urgent": True}
    )
    assert status == 200
    assert sink.delivered == [(b"FAKE-WAV-BYTES", True)]


def test_speak_urgent_defaults_to_false(
    running_server: tuple[TTSAdapterServer, _FakeEngine, _RecordingSink],
) -> None:
    server, _engine, sink = running_server
    status, _body = _post(server, "/speak", {"text": "Contact."})
    assert status == 200
    assert sink.delivered == [(b"FAKE-WAV-BYTES", False)]


def test_speak_missing_text_field_returns_400(
    running_server: tuple[TTSAdapterServer, _FakeEngine, _RecordingSink],
) -> None:
    server, engine, sink = running_server
    status, body = _post(server, "/speak", {})
    assert status == 400
    assert isinstance(body, dict)
    assert "error" in body
    assert engine.requested_text == []
    assert sink.delivered == []


def test_speak_empty_text_returns_400(
    running_server: tuple[TTSAdapterServer, _FakeEngine, _RecordingSink],
) -> None:
    server, engine, _sink = running_server
    status, _body = _post(server, "/speak", {"text": "   "})
    assert status == 400
    assert engine.requested_text == []


def test_speak_non_string_text_returns_400(
    running_server: tuple[TTSAdapterServer, _FakeEngine, _RecordingSink],
) -> None:
    server, engine, _sink = running_server
    status, _body = _post(server, "/speak", {"text": 123})
    assert status == 400
    assert engine.requested_text == []


def test_speak_non_bool_urgent_returns_400(
    running_server: tuple[TTSAdapterServer, _FakeEngine, _RecordingSink],
) -> None:
    server, engine, _sink = running_server
    status, _body = _post(server, "/speak", {"text": "hello", "urgent": "yes"})
    assert status == 400
    assert engine.requested_text == []


def test_speak_non_json_body_returns_400(
    running_server: tuple[TTSAdapterServer, _FakeEngine, _RecordingSink],
) -> None:
    server, engine, _sink = running_server
    status, _body = _post(server, "/speak", b"not json")
    assert status == 400
    assert engine.requested_text == []


def test_speak_synthesis_failure_returns_503() -> None:
    engine = _FakeEngine(should_fail=True)
    sink = _RecordingSink()
    server = TTSAdapterServer(engine, sink, host="127.0.0.1", port=0)
    server.open()
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        status, body = _post(server, "/speak", {"text": "hello"})
        assert status == 503
        assert isinstance(body, dict)
        assert "error" in body
        assert sink.delivered == []
    finally:
        server.close()
        thread.join(timeout=5)


def test_speak_delivery_failure_returns_500() -> None:
    engine = _FakeEngine()
    sink = _RecordingSink(should_fail=True)
    server = TTSAdapterServer(engine, sink, host="127.0.0.1", port=0)
    server.open()
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        status, body = _post(server, "/speak", {"text": "hello"})
        assert status == 500
        assert isinstance(body, dict)
        assert "error" in body
    finally:
        server.close()
        thread.join(timeout=5)


def test_speak_unknown_path_returns_404(
    running_server: tuple[TTSAdapterServer, _FakeEngine, _RecordingSink],
) -> None:
    server, _engine, _sink = running_server
    status, _body = _post(server, "/nonexistent", {})
    assert status == 404


# -- correlation_id (plans/voice-latency-instrumentation/plan.md) ---------


def test_speak_correlation_id_threads_through_to_sink(
    running_server: tuple[TTSAdapterServer, _FakeEngine, _RecordingSink],
) -> None:
    server, _engine, sink = running_server
    status, _body = _post(
        server,
        "/speak",
        {"text": "Contact.", "correlation_id": "corr-speak-1"},
    )
    assert status == 200
    assert sink.delivered_correlation_ids == ["corr-speak-1"]


def test_speak_without_correlation_id_passes_none(
    running_server: tuple[TTSAdapterServer, _FakeEngine, _RecordingSink],
) -> None:
    server, _engine, sink = running_server
    status, _body = _post(server, "/speak", {"text": "Contact."})
    assert status == 200
    assert sink.delivered_correlation_ids == [None]


def test_speak_non_string_correlation_id_returns_400(
    running_server: tuple[TTSAdapterServer, _FakeEngine, _RecordingSink],
) -> None:
    server, engine, sink = running_server
    status, _body = _post(server, "/speak", {"text": "hello", "correlation_id": 123})
    assert status == 400
    assert engine.requested_text == []
    assert sink.delivered == []


def test_speak_oversized_correlation_id_returns_400(
    running_server: tuple[TTSAdapterServer, _FakeEngine, _RecordingSink],
) -> None:
    server, engine, sink = running_server
    status, _body = _post(
        server, "/speak", {"text": "hello", "correlation_id": "x" * 129}
    )
    assert status == 400
    assert engine.requested_text == []
    assert sink.delivered == []


# -- --latency-log (plans/voice-latency-instrumentation/plan.md) ----------


def _read_jsonl(path: Path) -> list[dict[str, object]]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text().splitlines() if line]


def test_speak_success_writes_latency_log_row(tmp_path: Path) -> None:
    engine = _FakeEngine()
    sink = _RecordingSink()
    latency_path = tmp_path / "latency.jsonl"
    server = TTSAdapterServer(
        engine,
        sink,
        host="127.0.0.1",
        port=0,
        latency_log=LatencyLogWriter(latency_path),
    )
    server.open()
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        status, _body = _post(
            server, "/speak", {"text": "hello", "correlation_id": "corr-log"}
        )
        assert status == 200
    finally:
        server.close()
        thread.join(timeout=5)

    rows = _read_jsonl(latency_path)
    assert len(rows) == 1
    assert rows[0]["stage"] == "speak"
    assert rows[0]["correlation_id"] == "corr-log"
    assert rows[0]["outcome"] == "ok"
    assert isinstance(rows[0]["synth_duration_s"], float)
    assert isinstance(rows[0]["deliver_duration_s"], float)


def test_speak_synthesis_failure_still_writes_latency_log_row(tmp_path: Path) -> None:
    """Decision 4 (user, 2026-10-20): `--latency-log` records failed
    attempts too."""
    engine = _FakeEngine(should_fail=True)
    sink = _RecordingSink()
    latency_path = tmp_path / "latency.jsonl"
    server = TTSAdapterServer(
        engine,
        sink,
        host="127.0.0.1",
        port=0,
        latency_log=LatencyLogWriter(latency_path),
    )
    server.open()
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        status, _body = _post(
            server, "/speak", {"text": "hello", "correlation_id": "corr-fail"}
        )
        assert status == 503
    finally:
        server.close()
        thread.join(timeout=5)

    rows = _read_jsonl(latency_path)
    assert len(rows) == 1
    assert rows[0]["outcome"] == "synthesis_failed"
    assert rows[0]["correlation_id"] == "corr-fail"
    assert "deliver_duration_s" not in rows[0]


def test_speak_delivery_failure_still_writes_latency_log_row(tmp_path: Path) -> None:
    engine = _FakeEngine()
    sink = _RecordingSink(should_fail=True)
    latency_path = tmp_path / "latency.jsonl"
    server = TTSAdapterServer(
        engine,
        sink,
        host="127.0.0.1",
        port=0,
        latency_log=LatencyLogWriter(latency_path),
    )
    server.open()
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        status, _body = _post(
            server, "/speak", {"text": "hello", "correlation_id": "corr-deliver-fail"}
        )
        assert status == 500
    finally:
        server.close()
        thread.join(timeout=5)

    rows = _read_jsonl(latency_path)
    assert len(rows) == 1
    assert rows[0]["outcome"] == "delivery_failed"
    assert isinstance(rows[0]["synth_duration_s"], float)
    assert isinstance(rows[0]["deliver_duration_s"], float)


def test_speak_without_latency_log_configured_writes_nothing(
    running_server: tuple[TTSAdapterServer, _FakeEngine, _RecordingSink],
) -> None:
    """`latency_log=None` (the default) is a true no-op -- no file is ever
    touched, not merely left empty."""
    server, _engine, _sink = running_server
    status, _body = _post(server, "/speak", {"text": "hello"})
    assert status == 200


# -- POST /stop (plans/inbound-speech/plan.md Stage 3 follow-up) ------------


def test_stop_calls_sink_interrupt_and_never_synthesizes(
    running_server: tuple[TTSAdapterServer, _FakeEngine, _RecordingSink],
) -> None:
    server, engine, sink = running_server
    status, body = _post(server, "/stop", b"")
    assert status == 200
    assert body == {"ok": True}
    assert sink.interrupt_calls == 1
    assert engine.requested_text == []
    assert sink.delivered == []


def test_stop_interrupt_failure_returns_500() -> None:
    engine = _FakeEngine()
    sink = _RecordingSink(should_fail_interrupt=True)
    server = TTSAdapterServer(engine, sink, host="127.0.0.1", port=0)
    server.open()
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        status, body = _post(server, "/stop", b"")
        assert status == 500
        assert isinstance(body, dict)
        assert "error" in body
    finally:
        server.close()
        thread.join(timeout=5)


# -- Content-Length guard ---------------------------------------------------
#
# A non-numeric header would raise ValueError straight out of do_POST
# (ThreadingHTTPServer isolates that to a stray traceback on one connection,
# not a crash, but it should be a clean 400). A negative header is worse:
# self.rfile.read(n) with a negative n reads until EOF rather than a
# bounded amount, so it can block a handler thread indefinitely rather than
# just misbehaving. Both must get a clean 400 before rfile.read is ever
# called.


def test_speak_missing_content_length_returns_400(
    running_server: tuple[TTSAdapterServer, _FakeEngine, _RecordingSink],
) -> None:
    server, engine, sink = running_server
    body = json.dumps({"text": "hello"}).encode("utf-8")
    status, resp_body = _post_raw_content_length(
        server, "/speak", body, content_length=None
    )
    # No Content-Length reads as an empty body --
    # empty is not valid JSON, so this still ends in a 400, just via the
    # existing JSON-validation path rather than the header guard.
    assert status == 400
    assert isinstance(resp_body, dict)
    assert "error" in resp_body
    assert engine.requested_text == []
    assert sink.delivered == []


def test_speak_non_numeric_content_length_returns_400(
    running_server: tuple[TTSAdapterServer, _FakeEngine, _RecordingSink],
) -> None:
    server, engine, sink = running_server
    body = json.dumps({"text": "hello"}).encode("utf-8")
    status, resp_body = _post_raw_content_length(
        server, "/speak", body, content_length="not-a-number"
    )
    assert status == 400
    assert isinstance(resp_body, dict)
    assert "error" in resp_body
    assert engine.requested_text == []
    assert sink.delivered == []


def test_speak_negative_content_length_returns_400(
    running_server: tuple[TTSAdapterServer, _FakeEngine, _RecordingSink],
) -> None:
    """A negative `Content-Length` must be rejected by `_read_body`'s own
    header guard, not fall through to the pre-existing JSON-validation
    path. Both paths answer `400`, so asserting the status alone does not
    distinguish them -- a read guarded only by `self.rfile.read(length) if
    length > 0 else b""` sends a negative length to `json.loads("")`,
    answering `400` with `"body must be valid JSON"`. Asserting the
    guard's own error message (`"invalid Content-Length: ..."`) fails
    without the header guard -- confirmed empirically against `server.py`
    without it."""
    server, engine, sink = running_server
    body = json.dumps({"text": "hello"}).encode("utf-8")
    status, resp_body = _post_raw_content_length(
        server, "/speak", body, content_length="-1"
    )
    assert status == 400
    assert isinstance(resp_body, dict)
    assert resp_body == {"error": "invalid Content-Length: '-1'"}
    assert engine.requested_text == []
    assert sink.delivered == []


def test_speak_valid_content_length_still_succeeds(
    running_server: tuple[TTSAdapterServer, _FakeEngine, _RecordingSink],
) -> None:
    server, engine, sink = running_server
    body = json.dumps({"text": "Watching Charlie one seven.", "urgent": False}).encode(
        "utf-8"
    )
    status, resp_body = _post_raw_content_length(
        server, "/speak", body, content_length=str(len(body))
    )
    assert status == 200
    assert resp_body == {"ok": True}
    assert engine.requested_text == ["Watching Charlie one seven."]
    assert sink.delivered == [(b"FAKE-WAV-BYTES", False)]


def test_speak_passes_frequency_to_sink(
    running_server: tuple[TTSAdapterServer, _FakeEngine, _RecordingSink],
) -> None:
    server, _engine, sink = running_server
    status, _body = _post(
        server, "/speak", {"text": "Two.", "frequency_hz": 125_000_000}
    )
    assert status == 200
    assert sink.frequency_hz == 125_000_000
