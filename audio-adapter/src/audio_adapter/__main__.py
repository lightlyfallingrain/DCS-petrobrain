"""Run the `audio-adapter` process: `POST /speak` -> TTS synthesis -> one of
two delivery targets (`plans/audio-adapter-os-independent/plan.md`
Decision 4/5).

`--target local` (no other subproject required) plays the synthesized WAV
directly on this machine -- `afplay` on macOS/Linux, `winsound` on Windows
(`local_playback.make_local_sink`'s platform dispatch, Decision 2/6). This
is both the fastest way to iterate on voice/wording quality and the
guaranteed-deliverable local-dev path body-layer's crew session (speech
out is unconditional) needs to be testable without a live Windows/DCS
session, per `body-layer/CLAUDE.md`'s "testable without a live DCS
session" requirement.

`--target aircraft-layer` instead POSTs the WAV to a running aircraft-layer
collector's `POST /audio/play`, which plays it through `winsound` on the
Windows box -- the same `winsound` playback either way, this flag only
decides which machine it plays on.

Synthesis is always via `tts_engine.PiperEngine`, an HTTP client for
Piper's own long-lived `piper.http_server` process (started separately by
`run-scripts/run-piper-mac.sh`/`run-piper-windows.sh`, Decision 1/5) --
never spawned, supervised, or health-checked by this process.
`--piper-url` and `--piper-voice` select the server and voice;
`--wingman-voice` is the wingmen's radio readback voice (`[[WB-4]]`).

**Inbound speech** (`plans/inbound-speech/plan.md`): passing
`--whisper-model` also wires a `WhisperCliEngine` into the server, enabling
`POST /transcribe`/`GET /transcripts/poll`. Uses `--prompt` biasing
(`vocabulary.to_prompt()`), never `--grammar` (a grammar cannot decline,
so its failures are confident wrong commands rather than detectable
misses). Without `--whisper-model`, `POST /transcribe` answers `503` and
`GET /transcripts/poll` always drains empty -- a true no-op, same posture
as `--target aircraft-layer` requiring `--aircraft-layer-url`.

**Rules** (`plans/speech-rules/plan.md`): `PUT /rules`/
`GET /transcripts/poll`'s `X-Rules-Version` header are always on (no
flag) -- body-layer pushes its loaded `config/rules/*.lua` set here,
and the whisper prompt (when `--whisper-model` is given) is rebuilt from
the active rule set's own words when the rules or Petrovich's modes
change, via a *provider* callable rather than a fixed string computed
once at startup.

**Clip log** (testing aid): with `--whisper-model`, every recognised clip
is kept as a WAV plus a `clips.jsonl` row in
`audio-adapter/logs/clips-<stamp>/` (`clip_log.py`); `--no-clip-log` turns
it off.

Usage: python -m audio_adapter [--host HOST] [--port PORT] [--target local]
       [--piper-url URL] [--piper-voice VOICE] [--wingman-voice VOICE]
       [--whisper-model PATH]
       [--whisper-binary NAME]
   or: python -m audio_adapter --target aircraft-layer --aircraft-layer-url URL
"""

from __future__ import annotations

import argparse
import logging
from pathlib import Path
from typing import Any

from body_events import BodyEventPusher
from clip_log import ClipLogWriter
from latency_log import LatencyLogWriter
from local_playback import make_local_sink
from rule_patterns import CachedRulePromptProvider, RuleRegistry
from server import DEFAULT_HOST, DEFAULT_PORT, AudioSink, TTSAdapterServer
from stt_engine import DEFAULT_WHISPER_BINARY, WhisperCliEngine
from transcript_queue import TranscriptQueue
from tts_engine import (
    DEFAULT_PIPER_URL,
    DEFAULT_PIPER_VOICE,
    DEFAULT_WINGMAN_VOICE,
    PiperEngine,
)
from whisper_prompt import (
    RulePromptFitter,
    WhisperTokenCounter,
    first_pass_prompt,
    radio_prompt,
    radio_prompt_overflow,
)

logger = logging.getLogger(__name__)

#: `--clip-log`'s default: `audio-adapter/logs`, resolved from this file so
#: it does not depend on the directory the adapter is started from.
DEFAULT_CLIP_LOG_DIR = Path(__file__).resolve().parents[2] / "logs"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--host", default=DEFAULT_HOST, help="POST /speak listener host"
    )
    parser.add_argument(
        "--port", type=int, default=DEFAULT_PORT, help="POST /speak listener port"
    )
    parser.add_argument(
        "--target",
        choices=("local", "aircraft-layer"),
        default="local",
        help=(
            "delivery target for synthesized audio -- 'local' (default) "
            "plays on this machine (afplay on macOS, winsound on Windows), no "
            "other subproject needed; "
            "'aircraft-layer' POSTs the WAV to a running aircraft-layer "
            "collector's /audio/play (requires --aircraft-layer-url)"
        ),
    )
    parser.add_argument(
        "--aircraft-layer-url",
        default=None,
        help=(
            "aircraft-layer LAN API base URL, e.g. http://192.168.1.50:7791 "
            "-- required when --target aircraft-layer"
        ),
    )
    parser.add_argument(
        "--piper-url",
        default=DEFAULT_PIPER_URL,
        help="Piper's piper.http_server base URL (started separately, see "
        "run-scripts/run-piper-mac.sh / run-piper-windows.sh)",
    )
    parser.add_argument(
        "--piper-voice",
        default=DEFAULT_PIPER_VOICE,
        help="Piper voice model name, sent as the 'voice' field on every "
        "/synthesize request (e.g. en_GB-northern_english_male-medium)",
    )
    parser.add_argument(
        "--wingman-voice",
        default=DEFAULT_WINGMAN_VOICE,
        help="Piper voice for the wingmen's radio readbacks; download it into "
        "the Piper voices folder like the default",
    )
    parser.add_argument(
        "--whisper-binary",
        default=DEFAULT_WHISPER_BINARY,
        help=(
            "whisper-cli binary name or path, for inbound speech "
            "(POST /transcribe) -- resolved via PATH unless absolute/"
            "relative. Unused unless --whisper-model is also given."
        ),
    )
    parser.add_argument(
        "--whisper-model",
        default="",
        help=(
            "path to a whisper.cpp GGUF/GGML model file (ggml-small.en, "
            "research/2026-09-19-whisper-model-sweep.md) "
            "-- when given, wires POST /transcribe and GET /transcripts/"
            "poll. Omitted (default): both answer as if no recogniser is "
            "configured, a true no-op."
        ),
    )
    parser.add_argument(
        "--debug-api",
        action="store_true",
        help=(
            'testing aid: POST /debug/say {"text"} puts typed text through '
            "the command matcher onto the transcript queue, as if spoken"
        ),
    )
    parser.add_argument(
        "--debug",
        action="store_true",
        help="log every request at DEBUG level",
    )
    parser.add_argument(
        "--latency-log",
        type=Path,
        default=None,
        help=(
            "write one JSON line per /speak and /transcribe attempt "
            "(synthesis/delivery/recognition/match durations, correlation "
            "id, outcome -- including failures) -- joined with the capture "
            "process's own --latency-log and body-layer's logs by "
            "tools/join_voice_latency.py. Omitted (default): a true no-op."
        ),
    )
    parser.add_argument(
        "--clip-log",
        type=Path,
        default=DEFAULT_CLIP_LOG_DIR,
        help=(
            "testing aid: keep every recognised clip as a WAV "
            "plus a clips.jsonl row (transcript, match, the whisper prompt it "
            "was decoded with) in DIR/clips-<stamp>/, one directory per run. "
            "On by default when --whisper-model is given; default DIR is "
            "audio-adapter/logs (git-ignored)."
        ),
    )
    parser.add_argument(
        "--body-layer-url",
        default=None,
        help=(
            "body-layer's event listener, e.g. http://127.0.0.1:7806; push "
            "each spoken line's end and each recognised command there "
            "(off when absent; commands then wait for the poll)"
        ),
    )
    parser.add_argument(
        "--no-clip-log",
        action="store_true",
        help="do not keep recognised clips (turns --clip-log off)",
    )
    args = parser.parse_args()

    if args.target == "aircraft-layer" and args.aircraft_layer_url is None:
        parser.error("--target aircraft-layer requires --aircraft-layer-url")

    logging.basicConfig(
        level=logging.DEBUG if args.debug else logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
    )

    engine = PiperEngine(base_url=args.piper_url, voice=args.piper_voice)

    # Each spoken line's end, relayed to body-layer
    # (`plans/ac-b6-playback-stopped/plan.md`); off without --body-layer-url.
    body_events: BodyEventPusher | None = None
    if args.body_layer_url is not None:
        body_events = BodyEventPusher(args.body_layer_url)
        body_events.open()
    playback_event_sink = body_events.push_playback if body_events is not None else None

    sink: AudioSink
    if args.target == "aircraft-layer":
        from aircraft_client import AircraftLayerAudioSink

        sink = AircraftLayerAudioSink(base_url=args.aircraft_layer_url)
    else:
        sink = make_local_sink(on_event=playback_event_sink)

    # D1/D10 -- one `RuleRegistry`, shared between the server
    # (writes it on every `PUT /rules`) and the prompt provider below
    # (reads it on every recognition). `rule_prompt_provider` closes over
    # it rather than capturing a snapshot, so a rule pushed mid-sortie
    # changes the very next `/transcribe` call's prompt.
    rule_registry = RuleRegistry()
    # The radio channel's own rule set and prompt (`[[WB-4]]`): the wingmen's
    # commands, matched apart from Petrovich's.
    radio_registry = RuleRegistry()
    radio_prompt_provider = CachedRulePromptProvider(radio_registry, radio_prompt)

    # The prompt is fitted inside whisper.cpp's 224-token prompt budget,
    # counted with the model's own vocabulary (read from the same file
    # whisper runs). Out-of-mode rule words are cut first, and an overflow in any mode is reported back on
    # `PUT /rules` rather than whisper silently cutting the front.
    fitter = (
        RulePromptFitter(WhisperTokenCounter.from_ggml(args.whisper_model))
        if args.whisper_model
        else None
    )

    # D15: only rebuilds the prompt when the rules or Petrovich's modes
    # change, not on every `/transcribe` call -- see
    # `CachedRulePromptProvider`'s own docstring.
    rule_prompt_provider = CachedRulePromptProvider(
        rule_registry, fitter if fitter is not None else first_pass_prompt
    )

    def _prompt_truncation() -> tuple[str, ...]:
        assert fitter is not None
        return fitter.overflow(rule_registry.rules) + radio_prompt_overflow(
            radio_registry.rules, fitter.counter
        )

    stt_engine = (
        WhisperCliEngine(
            binary_path=args.whisper_binary,
            model_path=args.whisper_model,
            prompt=rule_prompt_provider,
        )
        if args.whisper_model
        else None
    )

    latency_log = (
        LatencyLogWriter(args.latency_log) if args.latency_log is not None else None
    )

    clip_log = (
        ClipLogWriter(args.clip_log)
        if stt_engine is not None and not args.no_clip_log
        else None
    )
    if clip_log is not None:
        logger.info("keeping recognised clips in %s", clip_log.directory)

    def _prompt_info() -> dict[str, Any]:
        info: dict[str, Any] = {
            "prompt": rule_prompt_provider(),
            "rules_version": rule_registry.version,
            "modes": sorted(rule_registry.modes),
        }
        if fitter is not None and fitter.last is not None:
            info["prompt_tokens"] = fitter.last.tokens
            info["prompt_removed"] = list(fitter.last.removed)
            info["prompt_truncated"] = list(fitter.last.truncated)
        return info

    # Recognised commands go to body-layer at once when it listens
    # (`[[AA-B10]]`); a failed push falls back to `GET /transcripts/poll`.
    transcript_queue = TranscriptQueue(
        pusher=body_events.push_transcript if body_events is not None else None
    )

    server = TTSAdapterServer(
        engine,
        sink,
        host=args.host,
        port=args.port,
        stt_engine=stt_engine,
        transcript_queue=transcript_queue,
        latency_log=latency_log,
        rule_registry=rule_registry,
        debug_api=args.debug_api,
        prompt_truncation=_prompt_truncation if fitter is not None else None,
        clip_log=clip_log,
        prompt_info=_prompt_info,
        playback_event_sink=playback_event_sink,
        radio_registry=radio_registry,
        radio_prompt=radio_prompt_provider,
        voices={"wingman": args.wingman_voice},
    )
    server.open()
    logger.info(
        "audio-adapter ready (target=%s, speech-input=%s)",
        args.target,
        "on" if stt_engine is not None else "off",
    )
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.close()
        if body_events is not None:
            body_events.close()


if __name__ == "__main__":
    main()
