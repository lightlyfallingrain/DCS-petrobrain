"""`audio-adapter`'s own inbound HTTP server -- `POST /speak`, the one call
body-layer's `AudioAdapterClient` makes for outbound speech
(`plans/tts-voice-output/plan.md`) -- plus the inbound-speech pair
`POST /transcribe` and `GET /transcripts/poll`
(`plans/inbound-speech/plan.md`).

Structurally a direct copy of `aircraft-layer/src/api/server.py`'s
`/text/push` handler shape (validate the JSON body, forward to a
collaborator, respond `200`/`400`/`503`/`500`) -- reused deliberately rather
than inventing a second request-parsing idiom. `GET /transcripts/poll`
copies that same file's `GET /f10_commands/poll` shape instead: drain a
bounded FIFO queue on every call, empty state `[]`, never `null`.

`POST /stop` is the interrupt-only counterpart to `/speak`: no body, no
synthesis, just `AudioSink.interrupt()` -- stop whatever is currently
playing/queued on the configured target and say nothing new. It exists
because `stop_talking` is a stated exception to this project's usual
readback/confirm rule (user direction: "no readback or confirmation, just
stop talking... more of a debug tool than crew feature") -- pushing an
urgent audio line through `/speak` to reach the aircraft-layer's
interrupt would be heard as "Copy." every time. `AudioSink.interrupt()`
reaches the same mechanism (for `--target aircraft-layer`, forwarding to
the aircraft layer's own `POST /audio/stop`; for `--target local`,
killing whatever `afplay` process is in flight) without ever synthesizing
or delivering anything.

`POST /playback/events` is the collector's report that one spoken line
ended (`plans/ac-b6-playback-stopped/plan.md`); it is validated and handed to
`playback_event_sink`, which relays it to body-layer (`body_events.py`).

This server is target-agnostic: it always synthesizes via a `TTSEngine`
(`tts_engine.py`) and then calls one `AudioSink.deliver`, without knowing
whether that sink plays the WAV locally (`--target local`, `afplay`) or
forwards it to the aircraft layer over HTTP (`--target aircraft-layer`,
`aircraft_client.py`) -- `__main__.py` is the only place that decides which
concrete sink is wired in (plan Decision 8).

`POST /transcribe`/`GET /transcripts/poll` are wired only when `__main__.py`
passes an `STTEngine` -- without one (`stt_engine=None`, the constructor
default), `POST /transcribe` answers `503` and `GET /transcripts/poll`
always drains an empty queue, the same "optional collaborator, 503 when
absent" posture `aircraft-layer/src/api/server.py`'s `text_sender`/
`command_sender`/`audio_sender` use for their own optional collaborators.

**Body-layer never sees audio, WAV paths, or engine names across this
seam** (`plans/inbound-speech/plan.md` Decision 6) -- `POST /transcribe`
decodes the WAV, recognises it, matches it, and enqueues text plus match
metadata only; nothing audio-shaped is ever stored in `TranscriptQueue` or
returned by `GET /transcripts/poll`.
"""

from __future__ import annotations

import base64
import binascii
import json
import logging
import re
import time
from collections.abc import Callable, Mapping
from dataclasses import replace
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from types import TracebackType
from typing import Any, Protocol, Self
from urllib.parse import parse_qs, urlparse

import vocabulary
from body_events import validate_playback_event
from clip_log import ClipLogWriter
from command_matcher import MatchResult, match_radio_transcript, match_transcript
from latency_log import LatencyLogWriter
from rule_patterns import (
    KNOWN_MODES,
    CompiledRule,
    RoutingProbeResult,
    RuleRegistry,
    RuleRejection,
    compile_rules,
    digit_hazards,
)
from second_pass import SecondPass, choose, plan_second_pass, targeted_prompt
from stt_engine import STTEngine, STTRecognitionError, Transcript
from transcript_queue import TranscriptEvent, TranscriptQueue
from tts_engine import TTSEngine, TTSSynthesisError
from whisper_prompt import radio_prompt as build_radio_prompt

logger = logging.getLogger(__name__)

#: Loopback only -- body-layer's `AudioAdapterClient` is expected to run on
#: the same box as this server (the Mac runs both Ollama/brain and TTS).
DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 7795

_SPEAK_PATH = "/speak"
_TRANSCRIBE_PATH = "/transcribe"
_TRANSCRIPTS_POLL_PATH = "/transcripts/poll"
_STOP_PATH = "/stop"
_RULES_PATH = "/rules"
#: The collector's report that one spoken line ended
#: (`plans/ac-b6-playback-stopped/plan.md`), relayed to body-layer.
_PLAYBACK_EVENTS_PATH = "/playback/events"
#: One small JSON object; anything larger is refused unread.
_MAX_PLAYBACK_EVENT_BYTES = 4096
#: Testing aid (debug API): typed text through
#: the same matcher and queue as a spoken command. Only with `--debug-api`.
_DEBUG_SAY_PATH = "/debug/say"
_MAX_DEBUG_SAY_LEN = 200

#: `X-Rules-Version` header name (D2). Module independence
#: forbids importing this constant into body-layer's own `belief.
#: audio_client.AudioAdapterClient` (the header's other reader) -- that
#: side spells the literal string itself; keeping it as a named constant
#: here is still worth it so every writer on *this* side agrees.
RULES_VERSION_HEADER = "X-Rules-Version"

#: The capture side mints a fixed ~12-char id (`uuid.uuid4().hex[:12]`,
#: `capture_loop.CaptureLoop`) -- a generous cap on what this server
#: accepts from any caller costs nothing and forecloses an attacker-
#: controlled LAN peer growing `--latency-log`/`--speech-log` without
#: bound (low-probability/low-impact on this project's single-user LAN
#: scope, but cheap to close outright).
_MAX_CORRELATION_ID_LEN = 128

#: The talk channels a clip may arrive on (`[[WB-4]]`): the intercom
#: (Petrovich) and the radio (the wingmen). Each has its own rule set,
#: collision-checked, matched and prompted apart, so the same wording may
#: mean one thing to Petrovich and another to the wingmen.
KNOWN_CHANNELS: tuple[str, ...] = ("ics", "radio")
DEFAULT_CHANNEL = "ics"
#: Longest voice role name `/speak` accepts.
_MAX_VOICE_LEN = 32


def _parse_modes(query: str, unknown_seen: set[str]) -> frozenset[str] | None:
    """`modes=flying,operator` from the poll's query string -> the known
    modes in it; `None` when the caller sent no `modes` (an older
    body-layer), so the current modes stay as they are. An unknown mode is
    dropped and logged once per name."""
    values = parse_qs(query, keep_blank_values=True).get("modes")
    if values is None:
        return None
    names = {n for v in values for n in v.split(",") if n}
    for name in sorted(names - KNOWN_MODES - unknown_seen):
        unknown_seen.add(name)
        logger.warning("ignoring unknown Petrovich mode %r on the poll", name)
    return frozenset(names & KNOWN_MODES)


def _validate_correlation_id(value: object) -> tuple[str | None, str | None]:
    """`None` is always valid (no id supplied). A present value must be a
    `str` of at most `_MAX_CORRELATION_ID_LEN` characters. Returns
    `(correlation_id, error)` -- exactly one of the pair is `None`,
    mirroring every other field validation in this module's handlers."""
    if value is None:
        return None, None
    if not isinstance(value, str) or len(value) > _MAX_CORRELATION_ID_LEN:
        return None, (
            "'correlation_id' must be a string of at most "
            f"{_MAX_CORRELATION_ID_LEN} characters"
        )
    return value, None


def _log_latency(
    latency_log: LatencyLogWriter | None,
    *,
    stage: str,
    correlation_id: str | None,
    outcome: str,
    **fields: float | None,
) -> None:
    """Writes one `--latency-log` row, if configured -- a true no-op
    otherwise. `fields` are whichever extra numeric fields this call site
    has -- the monotonic-derived timings (`synth_duration_s`/
    `deliver_duration_s`/`transcribe_duration_s`/`match_duration_s`) and,
    for `/transcribe`, the capture side's own `t_ptt_release_wall` (ordinary
    wall-clock, cross-machine, context only -- see `latency_log.py`'s
    module docstring on which fields the reducer trusts) -- passed straight
    through so each call site names its own, rather than this helper
    assuming a fixed shape across `/speak` and `/transcribe`."""
    if latency_log is None:
        return
    row: dict[str, object] = {
        "stage": stage,
        "correlation_id": correlation_id,
        "outcome": outcome,
    }
    row.update(fields)
    latency_log.write(row)


class AudioDeliveryError(RuntimeError):
    """Raised by an `AudioSink.deliver` implementation when it cannot
    deliver synthesized audio to its destination (local playback failure,
    or -- for the aircraft-layer sink -- a failed HTTP hop)."""


class AudioSink(Protocol):
    def deliver(
        self,
        audio: bytes,
        urgent: bool,
        correlation_id: str | None = None,
        *,
        frequency_hz: int | None = None,
    ) -> None:
        """Deliver synthesized WAV bytes to their destination. Raises
        `AudioDeliveryError` on failure -- this call itself never swallows
        anything; `_handle_speak` below is where the swallow-vs-fail
        decision for the HTTP response is made (plan Decision 5).

        `correlation_id` (`plans/voice-latency-instrumentation/plan.md`)
        is accepted and forwarded by every implementation of this
        protocol, purely for logging -- it never changes delivery
        behaviour. `None` (the default) for every caller that has none to
        give; only `AircraftLayerAudioSink` actually has anywhere to send
        it (the aircraft-layer worker thread's own enqueue/playback-start/
        playback-finish log lines)."""
        ...

    def interrupt(self) -> None:
        """Stop whatever this sink is currently delivering/playing and drop
        anything queued, without delivering anything new (`POST /stop`'s
        interrupt-only path, `stop_talking`'s stated exception to this
        project's usual readback/confirm rule). Raises `AudioDeliveryError`
        on failure, same contract as `deliver` -- `_handle_stop` below
        makes the same swallow-vs-fail call `_handle_speak` makes for
        `deliver`."""
        ...


def _routing_probe(text: str) -> RoutingProbeResult:
    """The collision check's own injected callable (D9) -- runs the
    *real* matcher with no rules -- the routing words alone -- so it is unaffected by
    whatever candidate rule is being checked) over one probe sentence.
    Lives here, not in `rule_patterns.py`, specifically to avoid the
    import cycle `rule_patterns`'s own `RoutingProbeResult` docstring
    explains."""
    result = match_transcript(text)
    return RoutingProbeResult(
        token=result.token,
        verb_anchored=result.verb_anchored,
        match_ratio=result.match_ratio,
    )


def _make_handler(
    engine: TTSEngine,
    sink: AudioSink,
    stt_engine: STTEngine | None,
    transcript_queue: TranscriptQueue,
    latency_log: LatencyLogWriter | None = None,
    rule_registry: RuleRegistry | None = None,
    debug_api: bool = False,
    prompt_truncation: Callable[[], tuple[str, ...]] | None = None,
    clip_log: ClipLogWriter | None = None,
    prompt_info: Callable[[], dict[str, Any]] | None = None,
    playback_event_sink: Callable[[str, str, str], None] | None = None,
    radio_registry: RuleRegistry | None = None,
    radio_prompt: Callable[[], str] | None = None,
    voices: Mapping[str, str] | None = None,
) -> type[BaseHTTPRequestHandler]:
    rule_state = rule_registry if rule_registry is not None else RuleRegistry()
    radio_state = radio_registry if radio_registry is not None else RuleRegistry()
    channel_states = {"ics": rule_state, "radio": radio_state}
    voice_names: Mapping[str, str] = voices if voices is not None else {}

    def radio_prompt_text() -> str:
        if radio_prompt is not None:
            return radio_prompt()
        return build_radio_prompt(radio_state.rules, frozenset())

    unknown_modes_seen: set[str] = set()

    class SpeakRequestHandler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            parsed = urlparse(self.path)
            path = parsed.path
            if path == _TRANSCRIPTS_POLL_PATH:
                # Body-layer reports Petrovich's modes on every poll; the
                # prompt provider re-fits on a change.
                modes = _parse_modes(parsed.query, unknown_modes_seen)
                if modes is not None and modes != rule_state.modes:
                    rule_state.modes = modes
                self._respond_json(
                    200,
                    [event.to_dict() for event in transcript_queue.drain_all()],
                    extra_headers=(
                        {RULES_VERSION_HEADER: rule_state.version}
                        if rule_state.version is not None
                        else None
                    ),
                )
                return
            self._respond_json(404, {"error": f"not found: {path}"})

        def do_PUT(self) -> None:
            path = urlparse(self.path).path
            if path == _RULES_PATH:
                self._handle_put_rules()
                return
            self._respond_json(404, {"error": f"not found: {path}"})

        def do_POST(self) -> None:
            path = urlparse(self.path).path
            if path == _SPEAK_PATH:
                self._handle_speak()
                return
            if path == _TRANSCRIBE_PATH:
                self._handle_transcribe()
                return
            if path == _STOP_PATH:
                self._handle_stop()
                return
            if path == _PLAYBACK_EVENTS_PATH:
                self._handle_playback_event()
                return
            if debug_api and path == _DEBUG_SAY_PATH:
                self._handle_debug_say()
                return
            self._respond_json(404, {"error": f"not found: {path}"})

        def _read_body(self) -> bytes | None:
            """Read the request body per `Content-Length`, guarding the
            header itself before touching `rfile`.

            A missing header reads as zero bytes. A non-numeric value
            would raise `ValueError` straight out of `do_POST` --
            `ThreadingHTTPServer` isolates that to a stray traceback on one
            connection rather than a crash, but a malformed request should
            get a clean `400`, not a traceback. A *negative* value is worse
            than cosmetic: `self.rfile.read(n)`
            with a negative `n` reads until EOF rather than a bounded
            amount, so on a connection with no EOF forthcoming that
            handler thread blocks indefinitely on a single bad request.
            Non-numeric and negative share one rejection branch below (same
            message, same `400`) since neither ever reaches `rfile.read`.
            Returns `None` (having already sent the `400`) when the header
            cannot be trusted."""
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
            return self.rfile.read(length) if length > 0 else b""

        def _handle_playback_event(self) -> None:
            """`POST /playback/events` -- validate one playback-ended event
            and hand it to `playback_event_sink` (body-layer relay). With no
            sink configured it is accepted and discarded: the collector
            need not know whether body-layer listens."""
            raw_header = self.headers.get("Content-Length", "0") or "0"
            try:
                length = int(raw_header)
            except ValueError:
                length = -1
            if length < 0 or length > _MAX_PLAYBACK_EVENT_BYTES:
                self._respond_json(
                    400, {"error": f"invalid Content-Length: {raw_header!r}"}
                )
                return
            raw_body = self.rfile.read(length) if length > 0 else b""
            try:
                data = json.loads(raw_body.decode("utf-8"))
            except (json.JSONDecodeError, UnicodeDecodeError):
                self._respond_json(400, {"error": "body must be valid JSON"})
                return
            event, error = validate_playback_event(data)
            if event is None:
                self._respond_json(400, {"error": error})
                return
            if playback_event_sink is not None:
                playback_event_sink(
                    event["correlation_id"], event["outcome"], event["reason"]
                )
            self._respond_json(200, {"ok": True})

        def _handle_speak(self) -> None:
            raw_body = self._read_body()
            if raw_body is None:
                return
            try:
                data = json.loads(raw_body.decode("utf-8"))
            except (json.JSONDecodeError, UnicodeDecodeError):
                self._respond_json(400, {"error": "body must be valid JSON"})
                return
            if not isinstance(data, dict):
                self._respond_json(400, {"error": "body must be a JSON object"})
                return

            text = data.get("text")
            if not isinstance(text, str) or not text.strip():
                self._respond_json(400, {"error": "'text' must be a non-empty string"})
                return

            urgent = data.get("urgent", False)
            if not isinstance(urgent, bool):
                self._respond_json(400, {"error": "'urgent' must be a boolean"})
                return

            correlation_id, error = _validate_correlation_id(data.get("correlation_id"))
            if error is not None:
                self._respond_json(400, {"error": error})
                return

            # Optional voice role (`[[WB-4]]`: "wingman"); absent is
            # Petrovich's voice. The role names a configured Piper voice,
            # never a model name taken from the request.
            voice_role = data.get("voice")
            if voice_role is not None and (
                not isinstance(voice_role, str)
                or len(voice_role) > _MAX_VOICE_LEN
                or voice_role not in voice_names
            ):
                self._respond_json(
                    400,
                    {"error": f"'voice' must be one of {sorted(voice_names)}"},
                )
                return

            frequency_hz = data.get("frequency_hz")
            if frequency_hz is not None and (
                type(frequency_hz) is not int or frequency_hz <= 0
            ):
                self._respond_json(
                    400, {"error": "'frequency_hz' must be a positive integer"}
                )
                return

            synth_start = time.monotonic()
            try:
                audio = (
                    engine.synthesize(text)
                    if voice_role is None
                    else engine.synthesize(text, voice=voice_names[voice_role])
                )
            except TTSSynthesisError as exc:
                logger.warning("TTS synthesis failed for %r: %s", text, exc)
                _log_latency(
                    latency_log,
                    stage="speak",
                    correlation_id=correlation_id,
                    outcome="synthesis_failed",
                    synth_duration_s=time.monotonic() - synth_start,
                )
                self._respond_json(503, {"error": f"synthesis failed: {exc}"})
                return
            synth_duration_s = time.monotonic() - synth_start

            deliver_start = time.monotonic()
            try:
                if frequency_hz is None:
                    sink.deliver(audio, urgent, correlation_id)
                else:
                    sink.deliver(
                        audio, urgent, correlation_id, frequency_hz=frequency_hz
                    )
            except AudioDeliveryError as exc:
                logger.warning("audio delivery failed for %r: %s", text, exc)
                _log_latency(
                    latency_log,
                    stage="speak",
                    correlation_id=correlation_id,
                    outcome="delivery_failed",
                    synth_duration_s=synth_duration_s,
                    deliver_duration_s=time.monotonic() - deliver_start,
                )
                self._respond_json(500, {"error": f"delivery failed: {exc}"})
                return

            # `deliver_duration_s` means "handed off to the sink" -- full
            # playback time for `--target local` (`deliver()` blocks on
            # `afplay`/`winsound` until the WAV finishes), but only an
            # *enqueue* ack for `--target aircraft-layer` (`POST /audio/play`
            # returns once the collector's queue has accepted the clip, not
            # once it has actually played -- see `AircraftLayerAudioSink`
            # and the aircraft-layer worker thread's own log lines for that
            # path's true playback timing).
            _log_latency(
                latency_log,
                stage="speak",
                correlation_id=correlation_id,
                outcome="ok",
                synth_duration_s=synth_duration_s,
                deliver_duration_s=time.monotonic() - deliver_start,
            )
            self._respond_json(200, {"ok": True})

        def _handle_transcribe(self) -> None:
            """`POST /transcribe` (`{"wav_b64": str, "channel"?: "ics"|"radio"}`) -- decode -> `STTEngine.
            transcribe` -> `command_matcher.match_transcript` -> enqueue one
            `TranscriptEvent`. Mirrors `_handle_audio_play`'s own base64
            decode shape (`aircraft-layer/src/api/server.py`), the existing
            precedent for taking audio over this project's HTTP seams.

            Never forwards the WAV or the engine name anywhere past this
            method -- only `transcript.text` and the matcher's output reach
            `TranscriptQueue` (module docstring's "body-layer never sees
            audio" invariant)."""
            if stt_engine is None:
                self._respond_json(503, {"error": "speech recognition not configured"})
                return

            raw_body = self._read_body()
            if raw_body is None:
                return
            try:
                data = json.loads(raw_body.decode("utf-8"))
            except (json.JSONDecodeError, UnicodeDecodeError):
                self._respond_json(400, {"error": "body must be valid JSON"})
                return
            if not isinstance(data, dict):
                self._respond_json(400, {"error": "body must be a JSON object"})
                return

            wav_b64 = data.get("wav_b64")
            if not isinstance(wav_b64, str) or not wav_b64:
                self._respond_json(
                    400, {"error": "'wav_b64' must be a non-empty string"}
                )
                return
            try:
                wav = base64.b64decode(wav_b64, validate=True)
            except (binascii.Error, ValueError) as exc:
                self._respond_json(
                    400, {"error": f"'wav_b64' is not valid base64: {exc}"}
                )
                return
            if not wav:
                self._respond_json(400, {"error": "'wav_b64' decoded to no bytes"})
                return

            correlation_id, error = _validate_correlation_id(data.get("correlation_id"))
            if error is not None:
                self._respond_json(400, {"error": error})
                return
            channel = data.get("channel", DEFAULT_CHANNEL)
            if channel not in KNOWN_CHANNELS:
                self._respond_json(
                    400, {"error": f"no vocabulary for channel {channel!r}"}
                )
                return
            t_ptt_release_wall = data.get("t_ptt_release_wall")
            if t_ptt_release_wall is not None and (
                not isinstance(t_ptt_release_wall, (int, float))
                or isinstance(t_ptt_release_wall, bool)
            ):
                self._respond_json(
                    400, {"error": "'t_ptt_release_wall' must be a number"}
                )
                return

            # The prompt this clip is decoded with, read before the decode
            # so a mid-decode `PUT /rules` cannot mislabel it. A radio clip
            # is decoded with the radio rules' own prompt.
            state = channel_states[channel]
            explicit_prompt = radio_prompt_text() if channel == "radio" else None
            clip_prompt: dict[str, Any]
            if channel == "radio":
                clip_prompt = {
                    "prompt": explicit_prompt,
                    "rules_version": state.version,
                }
            else:
                clip_prompt = (
                    prompt_info()
                    if clip_log is not None and prompt_info is not None
                    else {}
                )
            clip_prompt["channel"] = channel
            transcribe_start = time.monotonic()
            try:
                transcript = (
                    stt_engine.transcribe(wav)
                    if explicit_prompt is None
                    else stt_engine.transcribe(wav, prompt=explicit_prompt)
                )
            except STTRecognitionError as exc:
                logger.warning("speech recognition failed: %s", exc)
                if clip_log is not None:
                    clip_log.write(
                        wav,
                        correlation_id,
                        {
                            "outcome": "recognition_failed",
                            "error": str(exc),
                            **clip_prompt,
                        },
                    )
                _log_latency(
                    latency_log,
                    stage="transcribe",
                    correlation_id=correlation_id,
                    outcome="recognition_failed",
                    transcribe_duration_s=time.monotonic() - transcribe_start,
                )
                self._respond_json(503, {"error": f"recognition failed: {exc}"})
                return
            transcribe_duration_s = time.monotonic() - transcribe_start

            rules = state.rules
            anchor_words = state.anchor_words
            match_start = time.monotonic()
            match = (
                match_radio_transcript(transcript.text, rules)
                if channel == "radio"
                else match_transcript(
                    transcript.text, rules=rules, anchor_words=anchor_words
                )
            )
            match_duration_s = time.monotonic() - match_start
            first_transcript, first_match = transcript, match
            # The second pass re-decodes with Petrovich's spelling-alphabet
            # prompt; radio rules have no letter slots.
            second = plan_second_pass(match, rules) if channel == "ics" else None
            second_row: dict[str, Any] | None = None
            if second is not None:
                transcript, match, second_row = self._second_pass(
                    wav, second, transcript, match, rules, anchor_words
                )
            if clip_log is not None:
                clip_log.write(
                    wav,
                    correlation_id,
                    {
                        "outcome": "ok",
                        "transcript": first_transcript.text,
                        "confidence": first_transcript.confidence,
                        "token": first_match.token,
                        "match_ratio": first_match.match_ratio,
                        "ambiguous": first_match.ambiguous,
                        "partial": first_match.partial,
                        "slots": first_match.slots,
                        "transcribe_duration_s": transcribe_duration_s,
                        **clip_prompt,
                        "second_pass": second_row,
                    },
                )

            transcript_queue.push(
                TranscriptEvent(
                    transcript=transcript.text,
                    confidence=transcript.confidence,
                    token=match.token,
                    match_ratio=match.match_ratio,
                    verb_anchored=match.verb_anchored,
                    ambiguous=match.ambiguous,
                    t_wall=time.time(),
                    slots=match.slots,
                    correlation_id=correlation_id,
                    addressed=match.addressed,
                    partial=match.partial,
                    continuations=match.continuations,
                    match_step=match.match_step,
                    alternatives=match.alternatives,
                    pick_candidates=match.pick_candidates,
                    # Already parsed above for the latency log; also
                    # carried onto the row itself (`TranscriptEvent.t_ptt_release_wall`'s
                    # own docstring on why).
                    t_ptt_release_wall=(
                        float(t_ptt_release_wall)
                        if t_ptt_release_wall is not None
                        else None
                    ),
                    channel=channel,
                    radio_addressee=match.radio_addressee,
                )
            )
            _log_latency(
                latency_log,
                stage="transcribe",
                correlation_id=correlation_id,
                outcome="ok",
                transcribe_duration_s=transcribe_duration_s,
                match_duration_s=match_duration_s,
                second_pass_duration_s=(
                    second_row["duration_s"] if second_row is not None else None
                ),
                t_ptt_release_wall=(
                    float(t_ptt_release_wall)
                    if t_ptt_release_wall is not None
                    else None
                ),
            )
            self._respond_json(200, {"ok": True})

        def _second_pass(
            self,
            wav: bytes,
            second: SecondPass,
            transcript: Transcript,
            match: MatchResult,
            rules: tuple[CompiledRule, ...],
            anchor_words: frozenset[str],
        ) -> tuple[Transcript, MatchResult, dict[str, Any]]:
            """Decode `wav` again with `second.rule`'s
            targeted prompt and keep whichever result `second_pass.choose`
            picks. A failed pass 2 keeps pass 1. Returns the result to send
            and the clip log's `second_pass` row."""
            assert stt_engine is not None
            prompt = targeted_prompt(second.rule)
            row: dict[str, Any] = {
                "trigger": second.trigger,
                "rule": second.rule.id,
                "kind": second.kind,
                "prompt": prompt,
                "transcript": None,
                "token": None,
                "used": False,
            }
            start = time.monotonic()
            try:
                transcript_2 = stt_engine.transcribe(wav, prompt=prompt)
            except STTRecognitionError as exc:
                logger.warning("second whisper pass failed: %s", exc)
                row["error"] = str(exc)
                row["duration_s"] = time.monotonic() - start
                return transcript, match, row
            match_2 = match_transcript(
                transcript_2.text, rules=rules, anchor_words=anchor_words
            )
            row["duration_s"] = time.monotonic() - start
            row["transcript"] = transcript_2.text
            row["token"] = match_2.token
            chosen, used = choose(match, match_2, second)
            row["used"] = used
            return (transcript_2 if used else transcript), chosen, row

        def _handle_debug_say(self) -> None:
            """`POST /debug/say` (`{"text": str, "channel"?: "ics"|"radio"}`,
            testing aid) -- the text goes through `command_matcher.
            match_transcript` with that channel's rules and onto
            `TranscriptQueue` exactly as `_handle_transcribe` does after
            speech recognition, at confidence 1.0, so body-layer acts on it
            as a spoken command. Answers with what the matcher made of it."""
            raw_body = self._read_body()
            if raw_body is None:
                return
            try:
                data = json.loads(raw_body.decode("utf-8"))
            except (json.JSONDecodeError, UnicodeDecodeError):
                self._respond_json(400, {"error": "body must be valid JSON"})
                return
            text = data.get("text") if isinstance(data, dict) else None
            if not isinstance(text, str) or not text.strip():
                self._respond_json(400, {"error": "'text' must be a non-empty string"})
                return
            if len(text) > _MAX_DEBUG_SAY_LEN:
                self._respond_json(
                    400, {"error": f"'text' is over {_MAX_DEBUG_SAY_LEN} characters"}
                )
                return
            assert isinstance(data, dict)  # `text` was read from it
            channel = data.get("channel", DEFAULT_CHANNEL)
            if channel not in KNOWN_CHANNELS:
                self._respond_json(400, {"error": f"unknown channel {channel!r}"})
                return
            state = channel_states[channel]
            text = text.strip()
            match = (
                match_radio_transcript(text, state.rules)
                if channel == "radio"
                else match_transcript(
                    text, rules=state.rules, anchor_words=state.anchor_words
                )
            )
            transcript_queue.push(
                TranscriptEvent(
                    transcript=text,
                    confidence=1.0,
                    token=match.token,
                    match_ratio=match.match_ratio,
                    verb_anchored=match.verb_anchored,
                    ambiguous=match.ambiguous,
                    t_wall=time.time(),
                    slots=match.slots,
                    correlation_id=None,
                    addressed=match.addressed,
                    partial=match.partial,
                    continuations=match.continuations,
                    match_step=match.match_step,
                    alternatives=match.alternatives,
                    pick_candidates=match.pick_candidates,
                    channel=channel,
                    radio_addressee=match.radio_addressee,
                )
            )
            logger.info("debug say (%s): %r -> %s", channel, text, match.token)
            self._respond_json(
                200,
                {
                    "queued": text,
                    "token": match.token,
                    "match_ratio": match.match_ratio,
                    "verb_anchored": match.verb_anchored,
                    "ambiguous": match.ambiguous,
                    "addressed": match.addressed,
                    "slots": match.slots,
                },
            )

        def _handle_stop(self) -> None:
            """`POST /stop` (no request body -- `AudioSink.interrupt` takes
            no arguments) -- forwards straight to `sink.interrupt()`. No
            synthesis step, no engine involved: this is the interrupt-only
            path, not a shorter `/speak` call."""
            try:
                sink.interrupt()
            except AudioDeliveryError as exc:
                logger.warning("audio interrupt failed: %s", exc)
                self._respond_json(500, {"error": f"interrupt failed: {exc}"})
                return
            self._respond_json(200, {"ok": True})

        def _handle_put_rules(self) -> None:
            """`PUT /rules` (`{"version": str, "rules": [{"id", "patterns",
            "category", "mode"?, "channel"?}, ...], "callsign_flights"?: [str]}`,
            D1/D2/D16/D21/D25; no backward
            compatibility -- both ends of this wire are reloaded together
            on every push) -- parses and runs the collision check
            (`rule_patterns.compile_rules`, D9) over the full set body-layer
            currently has loaded, then swaps `rule_state`'s `rules`/
            `version`/`anchor_words` in via `RuleRegistry.swap` (D8, D15:
            `anchor_words` recomputed here, once, rather than per
            transcript). Answers `{"version", "accepted": [ids],
            "rejected": [{"id", "reason"}], "warnings": [str],
            "prompt_truncated": [words whisper will drop]}` -- `version` is
            always
            the value the caller sent, even when every rule in the push
            was rejected, so body-layer can tell "the adapter is current
            with this push" from "the adapter never got the push at all"
            (a differing/absent header on the next `/transcripts/poll`).

            `category` is validated the same way `id`/`patterns` already
            are (a missing or non-string value is the same 400 shape) but
            plays no part in `compile_rules`'s own matching/collision
            logic -- it is attached to each accepted `CompiledRule` by
            `dataclasses.replace` *after* `compile_rules` returns, purely
            so it rides along; nothing in this subproject reads it.

            `channel` (`[[WB-4]]`, default `"ics"`) splits the push into one
            rule set per talk channel: each is collision-checked on its own
            and swapped into its own registry under the same version."""
            raw_body = self._read_body()
            if raw_body is None:
                return
            try:
                data = json.loads(raw_body.decode("utf-8"))
            except (json.JSONDecodeError, UnicodeDecodeError):
                self._respond_json(400, {"error": "body must be valid JSON"})
                return
            if not isinstance(data, dict):
                self._respond_json(400, {"error": "body must be a JSON object"})
                return

            version = data.get("version")
            if not isinstance(version, str) or not version:
                self._respond_json(
                    400, {"error": "'version' must be a non-empty string"}
                )
                return
            rules_raw = data.get("rules")
            if not isinstance(rules_raw, list):
                self._respond_json(400, {"error": "'rules' must be a list"})
                return

            flights_raw = data.get("callsign_flights", [])
            if not isinstance(flights_raw, list) or not all(
                isinstance(flight, str) and re.fullmatch(r"[A-Za-z]+[0-9]", flight)
                for flight in flights_raw
            ):
                self._respond_json(
                    400,
                    {
                        "error": "'callsign_flights' must be a list of names with a flight digit"
                    },
                )
                return
            callsign_flights = frozenset(flight.lower() for flight in flights_raw)

            raw_pairs: dict[str, list[tuple[str, tuple[str, ...]]]] = {
                name: [] for name in KNOWN_CHANNELS
            }
            categories: dict[str, str] = {}
            rule_modes: dict[str, str | None] = {}
            for entry in rules_raw:
                if not isinstance(entry, dict):
                    self._respond_json(
                        400, {"error": "each item of 'rules' must be an object"}
                    )
                    return
                rule_id = entry.get("id")
                patterns_raw = entry.get("patterns")
                category = entry.get("category")
                patterns_valid = (
                    isinstance(patterns_raw, list)
                    and bool(patterns_raw)
                    and all(isinstance(p, str) and p for p in patterns_raw)
                )
                if (
                    not isinstance(rule_id, str)
                    or not rule_id
                    or not patterns_valid
                    or not isinstance(category, str)
                    or not category
                ):
                    self._respond_json(
                        400,
                        {
                            "error": (
                                "each rule needs a non-empty string 'id', "
                                "a non-empty list of non-empty string "
                                "'patterns', and a 'category'"
                            )
                        },
                    )
                    return
                assert isinstance(patterns_raw, list)  # patterns_valid narrowed it
                # Optional; absent or null is "always in mode".
                mode = entry.get("mode")
                if mode is not None and mode not in KNOWN_MODES:
                    self._respond_json(
                        400,
                        {
                            "error": (
                                f"rule {rule_id!r}: 'mode' must be null or one "
                                f"of {sorted(KNOWN_MODES)}"
                            )
                        },
                    )
                    return
                channel = entry.get("channel", DEFAULT_CHANNEL)
                if channel not in KNOWN_CHANNELS:
                    self._respond_json(
                        400,
                        {
                            "error": (
                                f"rule {rule_id!r}: 'channel' must be one of "
                                f"{list(KNOWN_CHANNELS)}"
                            )
                        },
                    )
                    return
                raw_pairs[channel].append((rule_id, tuple(patterns_raw)))
                categories[rule_id] = category
                rule_modes[rule_id] = mode

            accepted: list[CompiledRule] = []
            rejected: list[RuleRejection] = []
            for name in KNOWN_CHANNELS:
                channel_accepted, channel_rejected = compile_rules(
                    raw_pairs[name],
                    routing_probe=_routing_probe,
                    free_speech_guard=vocabulary.FREE_SPEECH_GUARD,
                    callsign_flights=callsign_flights,
                )
                channel_accepted = [
                    replace(
                        rule, category=categories[rule.id], mode=rule_modes[rule.id]
                    )
                    for rule in channel_accepted
                ]
                channel_states[name].swap(tuple(channel_accepted), version)
                accepted.extend(channel_accepted)
                rejected.extend(channel_rejected)
            # The words whisper would still cut off the front of the
            # prompt in some mode, even after fitting it; non-empty is a
            # failure body-layer reports loudly, never silently. Judged
            # here, over every mode, so a handover in flight never raises
            # it.
            truncated = prompt_truncation() if prompt_truncation is not None else ()
            hazards = digit_hazards(accepted)
            for hazard in hazards:
                logger.warning("rule digit hazard: %s", hazard)
            self._respond_json(
                200,
                {
                    "version": version,
                    "accepted": [rule.id for rule in accepted],
                    "rejected": [
                        {"id": rejection.id, "reason": rejection.reason}
                        for rejection in rejected
                    ],
                    "warnings": hazards,
                    "prompt_truncated": list(truncated),
                },
            )

        def _respond_json(
            self,
            status: int,
            body: Any,
            extra_headers: dict[str, str] | None = None,
        ) -> None:
            payload = json.dumps(body).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            for name, value in (extra_headers or {}).items():
                self.send_header(name, value)
            self.end_headers()
            self.wfile.write(payload)

        def log_message(self, format: str, *args: object) -> None:
            logger.debug("%s - %s", self.address_string(), format % args)

    return SpeakRequestHandler


class TTSAdapterServer:
    """Owns the `POST /speak` + `POST /transcribe` + `GET /transcripts/poll`
    + `PUT /rules` HTTP server; mirrors `aircraft-layer`'s
    `TelemetryAPIServer` open()/close()/serve_forever() shape.

    `stt_engine` defaults to `None` -- outbound-speech-only callers
    (tests, and any run with no recogniser configured) need not construct
    one;
    `_handle_transcribe` answers `503` in that case (module docstring).
    `transcript_queue` defaults to a fresh, empty `TranscriptQueue` --
    always constructed so `GET /transcripts/poll` always has something to
    drain (an empty list, not a 503), whether or not `stt_engine` is set.

    `rule_registry` (D1/D2) defaults to a fresh, empty
    `rule_patterns.RuleRegistry` -- `PUT /rules` has nothing accepted yet
    and `/transcripts/poll` carries no `X-Rules-Version` header, the same
    "additive, true no-op until something is pushed" posture every other
    optional collaborator here has. `__main__.py` constructs one and
    shares it with the whisper prompt provider too (D10), so a push is
    visible to recognition without restarting this process."""

    def __init__(
        self,
        engine: TTSEngine,
        sink: AudioSink,
        host: str = DEFAULT_HOST,
        port: int = DEFAULT_PORT,
        stt_engine: STTEngine | None = None,
        transcript_queue: TranscriptQueue | None = None,
        latency_log: LatencyLogWriter | None = None,
        rule_registry: RuleRegistry | None = None,
        debug_api: bool = False,
        prompt_truncation: Callable[[], tuple[str, ...]] | None = None,
        clip_log: ClipLogWriter | None = None,
        prompt_info: Callable[[], dict[str, Any]] | None = None,
        playback_event_sink: Callable[[str, str, str], None] | None = None,
        radio_registry: RuleRegistry | None = None,
        radio_prompt: Callable[[], str] | None = None,
        voices: Mapping[str, str] | None = None,
    ) -> None:
        self._engine = engine
        #: The radio channel's rules and prompt (`[[WB-4]]`); `None` is a
        #: fresh empty registry and a prompt built from it.
        self._radio_registry = radio_registry
        self._radio_prompt = radio_prompt
        #: `/speak`'s voice roles -> Piper voice names (`"wingman"`).
        self._voices = voices
        #: Where `POST /playback/events` goes (`BodyEventPusher.
        #: push_playback`); `None` accepts and discards.
        self._playback_event_sink = playback_event_sink
        #: `--clip-log` (testing aid): every `/transcribe`
        #: clip and what was heard, with the prompt from `prompt_info`.
        #: `None` is a true no-op.
        self._clip_log = clip_log
        self._prompt_info = prompt_info
        #: Reports what whisper will cut from the fitted
        #: prompt after each `PUT /rules`; `None` (no whisper model) is a
        #: true no-op and `prompt_truncated` answers empty.
        self._prompt_truncation = prompt_truncation
        self._debug_api = debug_api
        self._sink = sink
        self._host = host
        self._port = port
        self._stt_engine = stt_engine
        self._transcript_queue = (
            transcript_queue if transcript_queue is not None else TranscriptQueue()
        )
        #: `--latency-log` (`plans/voice-latency-instrumentation/plan.md`)
        #: -- `None` (the default) is a true no-op, same posture as
        #: every other optional collaborator on this class.
        self._latency_log = latency_log
        self._rule_registry = (
            rule_registry if rule_registry is not None else RuleRegistry()
        )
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
        """Bound port. Useful when constructed with `port=0` (OS-assigned)."""
        if self._httpd is None:
            raise RuntimeError("call open() before reading port")
        return int(self._httpd.server_address[1])

    def open(self) -> None:
        """Bind and start listening. Does not block."""
        self._httpd = ThreadingHTTPServer(
            (self._host, self._port),
            _make_handler(
                self._engine,
                self._sink,
                self._stt_engine,
                self._transcript_queue,
                self._latency_log,
                self._rule_registry,
                self._debug_api,
                self._prompt_truncation,
                self._clip_log,
                self._prompt_info,
                self._playback_event_sink,
                self._radio_registry,
                self._radio_prompt,
                self._voices,
            ),
        )
        logger.info("audio-adapter listening on %s:%d", self._host, self.port)

    def close(self) -> None:
        if self._httpd is not None:
            self._httpd.shutdown()
            self._httpd.server_close()
            self._httpd = None

    def serve_forever(self) -> None:
        """Serve requests until `close()` is called from another thread."""
        if self._httpd is None:
            raise RuntimeError("call open() before serve_forever()")
        self._httpd.serve_forever()
