"""Tests for `server.TTSAdapterServer`'s `POST /transcribe` and
`GET /transcripts/poll` (`plans/inbound-speech/plan.md` Stage 3).

Structural copy of `test_server.py`'s pattern (real loopback server,
recording/fake collaborator doubles) plus a recording `STTEngine` double
standing in for the real whisper-cli binary -- this file never shells out."""

from __future__ import annotations

import base64
import http.client
import json
import threading
import urllib.error
import urllib.request
from collections.abc import Iterator
from pathlib import Path

import pytest
from shipped_rules import DIRECTIONS

from clip_log import ClipLogWriter
from latency_log import LatencyLogWriter
from rule_patterns import RuleRegistry
from server import TTSAdapterServer
from stt_engine import STTRecognitionError, Transcript
from transcript_queue import TranscriptQueue


class _FakeTTSEngine:
    def synthesize(self, text: str) -> bytes:
        return b"FAKE-WAV-BYTES"


class _NullSink:
    def deliver(
        self, audio: bytes, urgent: bool, correlation_id: str | None = None
    ) -> None:
        pass


class _FakeSTTEngine:
    """Records requested WAV bytes; returns a fixed `Transcript` (or raises
    `STTRecognitionError`) regardless of content -- `command_matcher.
    match_transcript` runs for real against whatever text is returned, so
    these tests exercise the real match path, not a matcher double."""

    def __init__(
        self,
        text: str = "scan north",
        confidence: float = 0.9,
        should_fail: bool = False,
    ) -> None:
        self.text = text
        self.confidence = confidence
        self.should_fail = should_fail
        self.requested_wav: list[bytes] = []

    def transcribe(self, wav: bytes, prompt: str | None = None) -> Transcript:
        self.requested_wav.append(wav)
        if self.should_fail:
            raise STTRecognitionError("recognition failed (test double)")
        return Transcript(text=self.text, confidence=self.confidence, engine="fake")


def _make_server(
    stt_engine: _FakeSTTEngine | None,
) -> tuple[TTSAdapterServer, TranscriptQueue]:
    queue = TranscriptQueue()
    server = TTSAdapterServer(
        _FakeTTSEngine(),
        _NullSink(),
        host="127.0.0.1",
        port=0,
        stt_engine=stt_engine,
        transcript_queue=queue,
        rule_registry=RuleRegistry(rules=DIRECTIONS),
    )
    return server, queue


@pytest.fixture
def running_server_with_stt() -> Iterator[tuple[TTSAdapterServer, _FakeSTTEngine]]:
    engine = _FakeSTTEngine()
    server, _queue = _make_server(engine)
    server.open()
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield server, engine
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


def _get(server: TTSAdapterServer, path: str) -> tuple[int, object]:
    url = f"http://127.0.0.1:{server.port}{path}"
    try:
        with urllib.request.urlopen(url) as resp:
            return resp.status, json.loads(resp.read())
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read())


def _wav_b64(payload: bytes = b"FAKE-CLIP-BYTES") -> str:
    return base64.b64encode(payload).decode("ascii")


def _post_raw_content_length(
    server: TTSAdapterServer, path: str, body: bytes, content_length: str
) -> tuple[int, object]:
    """POST with a hand-set, possibly malformed `Content-Length` header --
    `urllib.request.Request` always computes a correct one from `data`, so
    reaching `server._read_body`'s header guard needs a lower-level client
    (see `test_server.py`'s twin helper for the `/speak` side of this same
    guard)."""
    conn = http.client.HTTPConnection("127.0.0.1", server.port, timeout=5)
    try:
        conn.putrequest("POST", path)
        conn.putheader("Content-Length", content_length)
        conn.endheaders()
        conn.send(body)
        resp = conn.getresponse()
        return resp.status, json.loads(resp.read())
    finally:
        conn.close()


def test_transcribe_then_poll_round_trips_a_matched_command(
    running_server_with_stt: tuple[TTSAdapterServer, _FakeSTTEngine],
) -> None:
    server, engine = running_server_with_stt
    status, body = _post(server, "/transcribe", {"wav_b64": _wav_b64()})
    assert status == 200
    assert body == {"ok": True}
    assert engine.requested_wav == [b"FAKE-CLIP-BYTES"]

    status, body = _get(server, "/transcripts/poll")
    assert status == 200
    assert isinstance(body, list)
    assert len(body) == 1
    event = body[0]
    assert event["transcript"] == "scan north"
    assert event["token"] == "scan_bearing_n"
    assert event["verb_anchored"] is True
    assert event["ambiguous"] is False
    assert isinstance(event["match_ratio"], float)
    assert isinstance(event["confidence"], float)
    assert isinstance(event["t_wall"], float)
    assert event["slots"] is None
    assert event["correlation_id"] is None
    assert event["addressed"] is False
    assert event["t_ptt_release_wall"] is None
    # Never audio-shaped fields.
    assert set(event) == {
        "transcript",
        "confidence",
        "token",
        "match_ratio",
        "verb_anchored",
        "ambiguous",
        "t_wall",
        "slots",
        "correlation_id",
        "addressed",
        "t_ptt_release_wall",
        # `[[BL-B171]]`: which matching step resolved the token.
        "match_step",
        # `[[WB-4]]`: the talk channel.
        "channel",
    }
    assert event["match_step"] == "exact"
    assert event["channel"] == "ics"


def test_transcribe_carries_a_parsed_bearing_through_to_poll(
    running_server_with_stt: tuple[TTSAdapterServer, _FakeSTTEngine],
) -> None:
    """`plans/voice-command-completeness/plan.md`'s regression guard:
    `MatchResult.slots` computed by `command_matcher.match_transcript` must
    not be dropped at this wire. A legal, resolved bearing survives
    `POST /transcribe` -> `GET /transcripts/poll` intact, inside the
    `slots` dict."""
    server, engine = running_server_with_stt
    engine.text = "scan bearing three two zero"
    status, body = _post(server, "/transcribe", {"wav_b64": _wav_b64()})
    assert status == 200
    assert body == {"ok": True}

    status, body = _get(server, "/transcripts/poll")
    assert status == 200
    assert isinstance(body, list)
    assert len(body) == 1
    event = body[0]
    assert event["token"] == "scan_bearing_deg"
    assert event["slots"] == {"bearing_degrees": 320}


def test_poll_drains_and_is_empty_afterwards(
    running_server_with_stt: tuple[TTSAdapterServer, _FakeSTTEngine],
) -> None:
    server, _engine = running_server_with_stt
    _post(server, "/transcribe", {"wav_b64": _wav_b64()})
    _get(server, "/transcripts/poll")
    status, body = _get(server, "/transcripts/poll")
    assert status == 200
    assert body == []


def test_poll_with_nothing_pending_returns_empty_list(
    running_server_with_stt: tuple[TTSAdapterServer, _FakeSTTEngine],
) -> None:
    server, _engine = running_server_with_stt
    status, body = _get(server, "/transcripts/poll")
    assert status == 200
    assert body == []


def test_two_transcribes_before_a_poll_both_survive(
    running_server_with_stt: tuple[TTSAdapterServer, _FakeSTTEngine],
) -> None:
    server, _engine = running_server_with_stt
    _post(server, "/transcribe", {"wav_b64": _wav_b64()})
    _post(server, "/transcribe", {"wav_b64": _wav_b64()})
    status, body = _get(server, "/transcripts/poll")
    assert status == 200
    assert isinstance(body, list)
    assert len(body) == 2


def test_non_command_speech_enqueues_with_null_token(
    running_server_with_stt: tuple[TTSAdapterServer, _FakeSTTEngine],
) -> None:
    engine = _FakeSTTEngine(text="the tanks are on the ridge")
    server, _queue = _make_server(engine)
    server.open()
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        _post(server, "/transcribe", {"wav_b64": _wav_b64()})
        status, body = _get(server, "/transcripts/poll")
        assert status == 200
        assert isinstance(body, list)
        assert body[0]["token"] is None
        # `verb_anchored` is not asserted `False` here: "weapons" (the
        # "weapons armed"/"weapons safe" pair, `vocabulary.py`'s own
        # comment) is a measured false anchor against "tanks" (`ratio ==
        # VERB_FLOOR` exactly), so this transcript anchors, but the
        # phrase-sequence score (the module's own "real defence") still
        # rejects it: `token` stays `None`, which is this test's actual
        # regression guard.
    finally:
        server.close()
        thread.join(timeout=5)


def test_wake_prefixed_speech_enqueues_as_addressed(
    running_server_with_stt: tuple[TTSAdapterServer, _FakeSTTEngine],
) -> None:
    """`plans/brain-tool-calls/plan.md` D4's wire note -- a transmission
    opening with the wake word round-trips `addressed: true` through
    `POST /transcribe` -> `GET /transcripts/poll`, carrying no command
    token (the wake word is checked before verb anchoring,
    `command_matcher.match_transcript`'s own docstring)."""
    server, engine = running_server_with_stt
    engine.text = "Petrovich, where's the Shilka?"
    status, body = _post(server, "/transcribe", {"wav_b64": _wav_b64()})
    assert status == 200
    assert body == {"ok": True}

    status, body = _get(server, "/transcripts/poll")
    assert status == 200
    assert isinstance(body, list)
    assert len(body) == 1
    event = body[0]
    assert event["token"] is None
    assert event["verb_anchored"] is False
    assert event["addressed"] is True


def test_transcribe_without_stt_engine_returns_503() -> None:
    server, _queue = _make_server(stt_engine=None)
    server.open()
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        status, body = _post(server, "/transcribe", {"wav_b64": _wav_b64()})
        assert status == 503
        assert isinstance(body, dict)
        assert "error" in body
    finally:
        server.close()
        thread.join(timeout=5)


def test_poll_without_stt_engine_configured_still_returns_empty_list() -> None:
    server, _queue = _make_server(stt_engine=None)
    server.open()
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        status, body = _get(server, "/transcripts/poll")
        assert status == 200
        assert body == []
    finally:
        server.close()
        thread.join(timeout=5)


def test_transcribe_recognition_failure_returns_503_and_does_not_enqueue() -> None:
    engine = _FakeSTTEngine(should_fail=True)
    server, _queue = _make_server(engine)
    server.open()
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        status, body = _post(server, "/transcribe", {"wav_b64": _wav_b64()})
        assert status == 503
        assert isinstance(body, dict)
        assert "error" in body
        status, body = _get(server, "/transcripts/poll")
        assert body == []
    finally:
        server.close()
        thread.join(timeout=5)


def test_transcribe_missing_wav_b64_returns_400(
    running_server_with_stt: tuple[TTSAdapterServer, _FakeSTTEngine],
) -> None:
    server, engine = running_server_with_stt
    status, body = _post(server, "/transcribe", {})
    assert status == 400
    assert isinstance(body, dict)
    assert "error" in body
    assert engine.requested_wav == []


def test_transcribe_invalid_base64_returns_400(
    running_server_with_stt: tuple[TTSAdapterServer, _FakeSTTEngine],
) -> None:
    server, engine = running_server_with_stt
    status, _body = _post(server, "/transcribe", {"wav_b64": "not-valid-base64!!"})
    assert status == 400
    assert engine.requested_wav == []


def test_transcribe_empty_decoded_audio_returns_400(
    running_server_with_stt: tuple[TTSAdapterServer, _FakeSTTEngine],
) -> None:
    server, engine = running_server_with_stt
    status, _body = _post(server, "/transcribe", {"wav_b64": _wav_b64(b"")})
    assert status == 400
    assert engine.requested_wav == []


def test_transcribe_non_json_body_returns_400(
    running_server_with_stt: tuple[TTSAdapterServer, _FakeSTTEngine],
) -> None:
    server, engine = running_server_with_stt
    status, _body = _post(server, "/transcribe", b"not json")
    assert status == 400
    assert engine.requested_wav == []


def test_speak_still_works_alongside_transcribe(
    running_server_with_stt: tuple[TTSAdapterServer, _FakeSTTEngine],
) -> None:
    server, _engine = running_server_with_stt
    status, body = _post(server, "/speak", {"text": "hello", "urgent": False})
    assert status == 200
    assert body == {"ok": True}


# -- correlation_id / t_ptt_release_wall (plans/voice-latency-instrumentation/
# plan.md Stage 2) --------------------------------------------------------


def test_transcribe_correlation_id_carries_through_to_poll(
    running_server_with_stt: tuple[TTSAdapterServer, _FakeSTTEngine],
) -> None:
    server, _engine = running_server_with_stt
    status, _body = _post(
        server,
        "/transcribe",
        {"wav_b64": _wav_b64(), "correlation_id": "corr-trans-1"},
    )
    assert status == 200
    status, body = _get(server, "/transcripts/poll")
    assert status == 200
    assert isinstance(body, list)
    assert body[0]["correlation_id"] == "corr-trans-1"


def test_transcribe_non_string_correlation_id_returns_400(
    running_server_with_stt: tuple[TTSAdapterServer, _FakeSTTEngine],
) -> None:
    server, engine = running_server_with_stt
    status, _body = _post(
        server, "/transcribe", {"wav_b64": _wav_b64(), "correlation_id": 123}
    )
    assert status == 400
    assert engine.requested_wav == []


def test_transcribe_oversized_correlation_id_returns_400(
    running_server_with_stt: tuple[TTSAdapterServer, _FakeSTTEngine],
) -> None:
    server, engine = running_server_with_stt
    status, _body = _post(
        server,
        "/transcribe",
        {"wav_b64": _wav_b64(), "correlation_id": "x" * 129},
    )
    assert status == 400
    assert engine.requested_wav == []


def test_transcribe_non_numeric_t_ptt_release_wall_returns_400(
    running_server_with_stt: tuple[TTSAdapterServer, _FakeSTTEngine],
) -> None:
    server, engine = running_server_with_stt
    status, _body = _post(
        server,
        "/transcribe",
        {"wav_b64": _wav_b64(), "t_ptt_release_wall": "not-a-number"},
    )
    assert status == 400
    assert engine.requested_wav == []


def test_transcribe_t_ptt_release_wall_is_accepted(
    running_server_with_stt: tuple[TTSAdapterServer, _FakeSTTEngine],
) -> None:
    server, engine = running_server_with_stt
    status, _body = _post(
        server,
        "/transcribe",
        {"wav_b64": _wav_b64(), "t_ptt_release_wall": 1234.5},
    )
    assert status == 200
    assert engine.requested_wav == [b"FAKE-CLIP-BYTES"]


def test_transcribe_t_ptt_release_wall_reaches_the_poll_row(
    running_server_with_stt: tuple[TTSAdapterServer, _FakeSTTEngine],
) -> None:
    """`plans/set-mark/plan.md` Stage 3/R1 -- before this, `t_ptt_
    release_wall` reached this endpoint (parsed above for the latency
    log) but never reached `GET /transcripts/poll` at all."""
    server, _engine = running_server_with_stt
    _post(
        server,
        "/transcribe",
        {"wav_b64": _wav_b64(), "t_ptt_release_wall": 1234.5},
    )
    status, body = _get(server, "/transcripts/poll")
    assert status == 200
    assert isinstance(body, list)
    assert body[0]["t_ptt_release_wall"] == 1234.5


# -- --latency-log (plans/voice-latency-instrumentation/plan.md) ----------


def _read_jsonl(path: Path) -> list[dict[str, object]]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text().splitlines() if line]


def test_transcribe_success_writes_latency_log_row(tmp_path: Path) -> None:
    engine = _FakeSTTEngine()
    latency_path = tmp_path / "latency.jsonl"
    server = TTSAdapterServer(
        _FakeTTSEngine(),
        _NullSink(),
        host="127.0.0.1",
        port=0,
        stt_engine=engine,
        latency_log=LatencyLogWriter(latency_path),
    )
    server.open()
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        status, _body = _post(
            server,
            "/transcribe",
            {"wav_b64": _wav_b64(), "correlation_id": "corr-trans-log"},
        )
        assert status == 200
    finally:
        server.close()
        thread.join(timeout=5)

    rows = _read_jsonl(latency_path)
    assert len(rows) == 1
    assert rows[0]["stage"] == "transcribe"
    assert rows[0]["correlation_id"] == "corr-trans-log"
    assert rows[0]["outcome"] == "ok"
    assert isinstance(rows[0]["transcribe_duration_s"], float)
    assert isinstance(rows[0]["match_duration_s"], float)


def test_transcribe_recognition_failure_still_writes_latency_log_row(
    tmp_path: Path,
) -> None:
    """Decision 4 (user, 2026-10-20): `--latency-log` records failed STT
    attempts too."""
    engine = _FakeSTTEngine(should_fail=True)
    latency_path = tmp_path / "latency.jsonl"
    server = TTSAdapterServer(
        _FakeTTSEngine(),
        _NullSink(),
        host="127.0.0.1",
        port=0,
        stt_engine=engine,
        latency_log=LatencyLogWriter(latency_path),
    )
    server.open()
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        status, _body = _post(
            server,
            "/transcribe",
            {"wav_b64": _wav_b64(), "correlation_id": "corr-trans-fail"},
        )
        assert status == 503
    finally:
        server.close()
        thread.join(timeout=5)

    rows = _read_jsonl(latency_path)
    assert len(rows) == 1
    assert rows[0]["outcome"] == "recognition_failed"
    assert rows[0]["correlation_id"] == "corr-trans-fail"
    assert "match_duration_s" not in rows[0]


def _post_with_clip_log(
    tmp_path: Path, engine: _FakeSTTEngine, expect: int
) -> ClipLogWriter:
    clip_log = ClipLogWriter(tmp_path)
    server = TTSAdapterServer(
        _FakeTTSEngine(),
        _NullSink(),
        host="127.0.0.1",
        port=0,
        stt_engine=engine,
        clip_log=clip_log,
        rule_registry=RuleRegistry(rules=DIRECTIONS),
        prompt_info=lambda: {"prompt": "scan left right", "prompt_removed": ["romeo"]},
    )
    server.open()
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        status, _body = _post(
            server,
            "/transcribe",
            {"wav_b64": _wav_b64(b"CLIP-AUDIO"), "correlation_id": "corr-clip"},
        )
        assert status == expect
    finally:
        server.close()
        thread.join(timeout=5)
    return clip_log


def test_transcribe_keeps_the_clip_with_transcript_match_and_prompt(
    tmp_path: Path,
) -> None:
    """`[[BL-B175]]` D: the WAV is kept and its row says what was heard,
    what it matched, and which prompt it was decoded with."""
    clip_log = _post_with_clip_log(tmp_path, _FakeSTTEngine(text="scan north"), 200)

    (row,) = _read_jsonl(clip_log.directory / "clips.jsonl")
    assert row["outcome"] == "ok"
    assert row["correlation_id"] == "corr-clip"
    assert row["transcript"] == "scan north"
    assert row["token"] is not None
    assert row["prompt"] == "scan left right"
    assert row["prompt_removed"] == ["romeo"]
    assert row["channel"] == "ics"
    assert (clip_log.directory / str(row["wav"])).read_bytes() == b"CLIP-AUDIO"


def test_transcribe_on_the_intercom_channel_is_accepted(
    running_server_with_stt: tuple[TTSAdapterServer, _FakeSTTEngine],
) -> None:
    server, _engine = running_server_with_stt
    status, _ = _post(server, "/transcribe", {"wav_b64": _wav_b64(), "channel": "ics"})
    assert status == 200


def test_transcribe_on_an_unknown_channel_is_a_400(
    running_server_with_stt: tuple[TTSAdapterServer, _FakeSTTEngine],
) -> None:
    """`[[BL-B175]]` A/E10 -- only the intercom and (`[[WB-4]]`) the radio
    have a rule set."""
    server, engine = running_server_with_stt
    status, body = _post(
        server, "/transcribe", {"wav_b64": _wav_b64(), "channel": "satcom"}
    )
    assert status == 400
    assert isinstance(body, dict) and "channel" in str(body["error"])
    assert engine.requested_wav == []


def test_transcribe_failure_still_keeps_the_clip(tmp_path: Path) -> None:
    clip_log = _post_with_clip_log(tmp_path, _FakeSTTEngine(should_fail=True), 503)

    (row,) = _read_jsonl(clip_log.directory / "clips.jsonl")
    assert row["outcome"] == "recognition_failed"
    assert (clip_log.directory / str(row["wav"])).read_bytes() == b"CLIP-AUDIO"


# -- Content-Length guard (security review, 2026-09-26) --------------------


def test_transcribe_non_numeric_content_length_returns_400(
    running_server_with_stt: tuple[TTSAdapterServer, _FakeSTTEngine],
) -> None:
    server, engine = running_server_with_stt
    body = json.dumps({"wav_b64": _wav_b64()}).encode("utf-8")
    status, resp_body = _post_raw_content_length(
        server, "/transcribe", body, content_length="not-a-number"
    )
    assert status == 400
    assert isinstance(resp_body, dict)
    assert "error" in resp_body
    assert engine.requested_wav == []


def test_transcribe_negative_content_length_returns_400(
    running_server_with_stt: tuple[TTSAdapterServer, _FakeSTTEngine],
) -> None:
    """See `test_server.test_speak_negative_content_length_returns_400`'s
    docstring: a status-only assertion also passes without the header
    guard, for the same reason -- a `length > 0` read guard alone keeps a
    negative length from ever reaching `rfile.read`, landing on `400` via
    the JSON-validation path instead. Asserting the guard's own error
    message distinguishes the two, confirmed empirically."""
    server, engine = running_server_with_stt
    body = json.dumps({"wav_b64": _wav_b64()}).encode("utf-8")
    status, resp_body = _post_raw_content_length(
        server, "/transcribe", body, content_length="-1"
    )
    assert status == 400
    assert isinstance(resp_body, dict)
    assert resp_body == {"error": "invalid Content-Length: '-1'"}
    assert engine.requested_wav == []


def test_transcribe_valid_content_length_still_succeeds(
    running_server_with_stt: tuple[TTSAdapterServer, _FakeSTTEngine],
) -> None:
    server, engine = running_server_with_stt
    body = json.dumps({"wav_b64": _wav_b64()}).encode("utf-8")
    status, resp_body = _post_raw_content_length(
        server, "/transcribe", body, content_length=str(len(body))
    )
    assert status == 200
    assert resp_body == {"ok": True}
    assert engine.requested_wav == [b"FAKE-CLIP-BYTES"]
