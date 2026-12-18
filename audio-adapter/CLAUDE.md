# audio-adapter/CLAUDE.md

Subproject instructions for the Audio Adapter. Augments root `CLAUDE.md` — read that first for
overall Petrobrain architecture; this file adds stack/testing/structure specifics that apply only
within `audio-adapter/`.

See `plans/tts-voice-output/plan.md` for the outbound-TTS design rationale this subproject was
originally built against (Decisions 1-8) and `research/2026-09-17-tts-audio-transport-recon.md`
for the DCS-SR-ExternalAudio/`winsound`/`say` recon it was built against. **`say` is gone**: see
`plans/audio-adapter-os-independent/plan.md` (`AA-6`) for why/how Piper replaced it on both OSes,
and `research/2026-10-19-piper-cross-platform-recon.md` (incl. its two 2026-10-20 addenda) for the
Piper-specific recon that plan was built against.

**Renamed from `srs-adapter` on 2026-09-20.** DCS-SRS was dropped as a planned dependency for
outbound audio — Slice 1 already posts synthesized WAV to the aircraft-layer collector, which
plays it via `winsound`, and never wired an `DCS-SR-ExternalAudio.exe` call. The rename tracks
that reality; SRS ICS injection (Slice 2, "Next" in `ROADMAP/audio-adapter-roadmap.md`) remains the plan for going over
the real DCS-SRS product, and every mention of the literal DCS-SRS product elsewhere in this file
is unchanged — only this subproject's own name, module (`audio_adapter`), classes
(`AudioAdapterClient`/`AudioAdapterError`), CLI flag (`--audio-adapter-url`), and paths moved.

## What this is

Makes Petrovich's already-generated spoken text (`body-layer`'s `CrewConsole`/`OutgoingSpeech`)
audible: synthesizes it via TTS and delivers the resulting WAV to one of two targets. This is a new
sibling subproject, not a body-layer or aircraft-layer concern — `division-or-responsibility.md`'s
"Speech / audio (SRS ICS)" section already called this out as its own thin component before this
plan existed, and root `CLAUDE.md`'s module-independence rule forecloses importing a TTS helper
straight into body-layer (the world-model↔body-layer in-process import is the *sole* sanctioned
exception).

- `POST /speak` (`{"text": str, "urgent": bool}`) is the one inbound call, made by body-layer's
  `AudioAdapterClient`.
- **`--target local`** (default) synthesizes and plays the WAV directly on this machine via
  `afplay` — no other subproject needs to be running. This is both the fastest way to iterate on
  voice/wording quality and the permanent guaranteed-deliverable dev path (plan's "Second-Order
  Effect": if a later SRS-injection slice's live test fails, this is what ships).
- **`--target aircraft-layer`** POSTs the WAV (base64, `{"audio_b64", "urgent"}`) to a running
  aircraft-layer collector's `POST /audio/play`, which plays it through `winsound` on the Windows
  box.
- SRS ICS injection (`DCS-SR-ExternalAudio.exe --modulations INTERCOM --unitId <player unit id>`)
  is **deliberately deferred** to a follow-on slice. Note the recon's main body doubts the Mi-24P
  has an SRS-visible intercom at all — **its two addenda correct that**: stock SRS does declare an
  Intercom radio for this airframe (100.0 MHz, modulation 2), so the path is known-reachable rather
  than speculative. Read the addenda, not just the Findings section. ICS is also the *only*
  acceptable target (user constraint): the player stays on the mission frequency and the SPU-8
  selects one source at a time, so frequency injection is rejected rather than held as a fallback.
  See `ROADMAP/` in this directory (one file per entry, indexed by
  `ROADMAP/audio-adapter-roadmap.md`; `ROADMAP.md` is a four-line pointer) for that slice's full requirements, including the
  always-available-regardless-of-selector property it has to satisfy.

**Inbound speech (Slice 3, `plans/inbound-speech/plan.md`, Stages 1-3 landed)**: recognises the
same 15-token scan/watch/cancel command vocabulary `body-layer`'s `CrewConsole.handle_command`
already dispatches (originally reached via the DCS F10 radio menu, now removed by `BL-B96` --
voice is the only transport), spoken instead of clicked. Stage 1 was a **stop/go gate** (99.2% top-1 on the user's
own corpus, `research/2026-09-19-corpus-bench-results.md` — cleared) before any capture/transit/
PTT wiring was built; Stage 2 added the matcher (`command_matcher.py`); Stage 3 wires it to HTTP:
`POST /transcribe` (a base64 WAV in, `WhisperCliEngine.transcribe` -> `command_matcher.
match_transcript` -> enqueued) and `GET /transcripts/poll` (drains `transcript_queue.
TranscriptQueue`, the seven-field row `body-layer`'s `AudioAdapterClient.get_transcripts()`
consumes). Both are optional-collaborator gated on `TTSAdapterServer`'s `stt_engine` param — pass
`--whisper-model` to `python -m audio_adapter` to wire a real `WhisperCliEngine` (Stage 1's settled
config: `small.en` + `--prompt`, never `--grammar`); without it, `POST /transcribe` answers `503`
and `GET /transcripts/poll` always drains empty, a true no-op. A Stage 3 follow-up (user direction
2026-09-20) adds `POST /stop`, the interrupt-only counterpart to `/speak` that `body-layer`'s
`stop_talking` token needs to interrupt playback and say nothing — no readback, an exception to
this project's usual readback/confirm rule; see `src/server.py`'s entry below. See "Structure" below for
`stt_engine.py`/`vocabulary.py`/`command_matcher.py`/`transcript_queue.py`/`tools/stt_bench.py`,
and that tool's own module docstring for how to record a corpus and run the bench.

**Stage 4 (capture/PTT) landed 2026-09-22**: `python -m audio_adapter.capture` records while a
talk control is held and POSTs the clip to `POST /transcribe`. Two PTT sources behind one
`PTTSource` protocol — `KeyTogglePTT` (space starts, space stops; a terminal gets no key-release
event, the same wall `tools/record_corpus.py` hit) so the whole chain runs on the Mac, and
`JoystickPTT` over `winmm.joyGetPosEx` for the Windows box. Stage 5 adds a third, the real Mi-24P
intercom trigger, and changes nothing else. Capture deliberately knows nothing about recognition:
it posts a WAV and the result comes back through body-layer's `GET /transcripts/poll`, so it can
run on a machine with no model on it.

## Tech stack

- Python 3.11+, fully type-hinted, `mypy --strict` (`pyproject.toml`). Stdlib only for this
  subproject's own code (`http.server`, `urllib.request`, `subprocess`, `json`, `base64`,
  `argparse`) — no dependencies declared, consistent with `world-model/`'s and
  `aircraft-layer/`'s dependency policy.
- **The STT engine is an external binary, never a package dependency**, mirroring the TTS engine's
  own rule (`plans/inbound-speech/plan.md` Decision 1): `stt_engine.WhisperCliEngine` shells out to
  whisper.cpp's `whisper-cli`. (A `WindowsSpeechEngine` driving `System.Speech` existed briefly and
  was removed 2026-09-19 without ever running -- it has no free-dictation mode, and this project's
  two-tier design needs one; see `stt_engine.py`'s module docstring.) **The whisper CLI/JSON
  contract has been verified against a live binary** — no `whisper-cli` binary and no Windows box
  were available while writing Stage 1 — both are written from each tool's public documented
  surface; `tools/stt_bench.py` run against real binaries is what validates or corrects them. See
  `stt_engine.py`'s module docstring before debugging a real run that behaves unexpectedly.
- **The TTS engine is Piper on both OSes, talked to over HTTP** (`plans/
  audio-adapter-os-independent/plan.md` Decision 1): `tts_engine.PiperEngine` is a pure stdlib
  `urllib`/`json` HTTP client for Piper's own long-lived `piper.http_server` process, started
  independently by `run-scripts/run-piper-mac.sh`/`run-piper-windows.sh` — this subproject never
  spawns, supervises, or health-checks it. `TTSEngine` is a small `Protocol` (`synthesize(text) ->
  bytes`), unchanged by the swap. **No standalone Piper binary works on the Mac** (the archived
  macOS arm64 release is an x86_64 binary, `research/2026-10-19-piper-cross-platform-recon.md`'s
  2026-10-20 addendum) — Piper is `piper-tts` installed in a venv of its own, pinned to an
  interpreter `onnxruntime` ships wheels for (measured: `python3.12` on the Mac). This relaxes the
  "external binary, not a package" rule from "binary" to "external interpreter + package," same
  posture, different packaging — `audio-adapter`'s own code stays stdlib-only either way.
  `MacSayEngine` (macOS `say`) is removed entirely, not kept behind a flag — Piper runs on both
  OSes with the same voice and the same behaviour.
- **Piper outage announcement** (Decision 3's amendment): `PiperEngine` tracks a `healthy`/`down`
  state and logs one `WARNING` line on the first synthesis failure after a success (or ever), DEBUG
  for subsequent failures in the same outage, and one `WARNING` recovery line on the first success
  after an outage — otherwise a mid-sortie Piper death leaves Petrovich silent for the rest of the
  sortie with nothing saying why. See `tts_engine.py`'s own docstring for the full mechanism.
- Formatter/linter: `ruff format` / `ruff check`.
- Test runner: `pytest`.
- **Failure posture mirrors `/text/push`'s swallow-and-continue shape, not
  `/command/petrovich_search`'s propagate shape** (plan Decision 5): a synthesis failure inside
  this server answers `503`; a delivery failure (playback or the aircraft-layer HTTP hop) answers
  `500`; either way `CrewConsole._print`'s own `try/except` on the body-layer side is what stops a
  single failed line from ever halting a batch or the poll loop — this server itself never crashes
  on a bad request.

## Commands

```sh
ruff format audio-adapter/src audio-adapter/tests   # format
ruff check audio-adapter/src audio-adapter/tests    # lint
cd audio-adapter && .venv/bin/mypy src            # type check (strict) -- CWD-only config discovery, see below
pytest audio-adapter/tests -q                     # test
```

**`mypy` must run from inside the subproject.** Its config discovery is CWD-only, so
`mypy audio-adapter/src` from the repo root silently drops `strict` and the CWD-relative `mypy_path`
(root `CLAUDE.md`, "Subprojects"). Measured on world-model, 2026-10-09: the root form reports a
phantom `scipy-stubs` import error on a tree that `cd world-model && .venv/bin/mypy src` calls
clean. All five subprojects carried the broken form until then; `brain-layer/CLAUDE.md` did not,
which is the shape to match.

Run a single test: `pytest audio-adapter/tests/test_file.py::test_name -q`.

**Piper must be started first, separately, on every target** (`plans/
audio-adapter-os-independent/plan.md` Decision 1) — `run-scripts/run-piper-mac.sh` /
`run-piper-windows.sh` start `piper.http_server` from Piper's own venv, bound to
`127.0.0.1:7800`. This process is never spawned or supervised by `audio_adapter` itself; without
it running, every `/speak` call fails (`503`) regardless of `--target`, including `--target
local` — Piper's HTTP server is a dependency of synthesis itself, not of the aircraft-layer
delivery path.

**Running the server** (`src/audio_adapter/__main__.py`'s `main()`): `src` isn't installed as a
package, same non-optional-`PYTHONPATH` situation as `aircraft-layer`'s collector and
`body-layer`'s logger. From `cd audio-adapter`, with Piper already running:

```sh
PYTHONPATH=src .venv/bin/python -m audio_adapter
```

(Or `source .venv/bin/activate` first, then `python -m audio_adapter`.) `--piper-url` (default
`http://127.0.0.1:7800`) and `--piper-voice` (default `en_GB-northern_english_male-medium`) rarely
need overriding — pass them only if Piper is bound elsewhere or you want a different voice model
already present in its `--data-dir`. Hear a spoken line with no other subproject running
(`--target local` is the default):

```sh
curl -X POST http://127.0.0.1:7795/speak -d '{"text": "Watching Charlie one seven.", "urgent": false}'
```

**`--host` defaults to `127.0.0.1`,** because this server was built as a Mac-local collaborator of
body-layer's. **The capture process (Slice 3 Stage 4/5) calls in from the Windows box, so that flight
needs `--host 0.0.0.0`** — and then macOS's application firewall blocks the incoming connection until
the *resolved* interpreter is allowed (the venv's `python` is a symlink; the firewall registers its
target, and the Homebrew path carries a version number, so an upgrade silently revokes it). The
default is deliberately left on loopback rather than widened: a public release should not ship
listening on every interface, and `/speak`/`/transcribe`/`/stop` carry no authentication.

Add `--target aircraft-layer --aircraft-layer-url http://<aircraft-layer-host>:7791` to POST the
synthesized WAV to a running aircraft-layer collector instead (needs `aircraft-layer`'s collector
running standalone; does not need DCS running — see `aircraft-layer/WORKFLOW.md`).

Add `--whisper-model /path/to/ggml-small.en.bin` (Stage 1's settled model — `--whisper-binary`
defaults to `whisper-cli` on `PATH`) to also wire inbound speech recognition. Recognise a WAV file
end to end with no other subproject running:

```sh
python3 -c "import base64,json; print(json.dumps({'wav_b64': base64.b64encode(open('/path/to/clip.wav','rb').read()).decode()}))" > /tmp/transcribe.json
curl -X POST http://127.0.0.1:7795/transcribe -d @/tmp/transcribe.json
curl http://127.0.0.1:7795/transcripts/poll
```

**Capture** (`python -m audio_adapter.capture`) runs wherever the microphone is, and needs an
adapter with `--whisper-model` running somewhere to post to. On the Mac, space is the talk control,
so the whole chain is exercisable with no Windows box and no joystick:

```sh
PYTHONPATH=src .venv/bin/python -m audio_adapter.capture            # SPACE starts, SPACE stops
PYTHONPATH=src .venv/bin/python -m audio_adapter.capture \
  --adapter-url http://<mac-ip>:7795 --ptt joystick --joystick-button 7 --input-device Headset
```

Run `PYTHONPATH=src python tools/probe_joystick.py` on the Windows box first to get the device id
and button number — and remember it numbers buttons from 0 while DCS's binding UI numbers from 1.

**Voice-latency instrumentation (`plans/voice-latency-instrumentation/plan.md`)**: both
`python -m audio_adapter.capture` and `python -m audio_adapter` take `--latency-log PATH` (default
off, a true no-op when absent). Capture mints a `correlation_id` at PTT release and threads it
(plus the release timestamp) through `POST /transcribe`/`POST /speak`'s own optional body fields;
the server times synthesis/delivery (`/speak`) and recognition/match (`/transcribe`) with
`time.monotonic()` and writes one `--latency-log` row per attempt, including failures. Reduce one
or more `--latency-log`/body-layer `--speech-log`/`--belief-truth-log` files with
`body-layer/tools/join_voice_latency.py` for the joined per-utterance timeline — see that script's
own module docstring for how to read one.

`POST /transcribe`'s response is just `{"ok": true}` — the recognised text and match metadata land
in the queue `GET /transcripts/poll` drains (`{"transcript", "confidence", "token", "match_ratio",
"verb_anchored", "ambiguous", "t_wall"}` per entry, `[]` when nothing is pending), the same seven
fields `body-layer`'s `AudioAdapterClient.get_transcripts()`/`CrewConsole.handle_transcript`
consume.

## Testing

- `tests/test_tts_engine.py` (`plans/audio-adapter-os-independent/plan.md` Decision 6) —
  `PiperEngine` against a real loopback `http.server.HTTPServer` double, mirroring
  `test_aircraft_client.py`'s "real socket, not a double" posture (POSTs `{"text", "voice"}`,
  non-200/connection-refused/empty-body all raise `TTSSynthesisError`), plus the outage-
  announcement state machine (first failure logs `WARNING`, subsequent failures `DEBUG`, first
  recovery logs `WARNING`). No live Piper needed for this class, cross-platform by construction.
  **Plus one skip-gated live test**, `AUDIO_ADAPTER_PIPER_URL`-gated, mirroring
  `test_stt_engine.py`'s env-var convention below — exercises a real running `piper.http_server`
  end to end for a developer who has one up.
- `tests/test_stt_engine.py` — `WhisperCliEngine` against the **real** `whisper-cli` binary and a
  committed short WAV fixture (`tests/fixtures/sample.wav`), following `test_tts_engine.py`'s
  former real-binary posture (`test_tts_engine.py` itself moved to a loopback double once `say`
  was replaced by Piper's HTTP server, see above) — whisper.cpp is not guaranteed present on every
  dev machine, so that test class is `pytest.mark.skipif`-gated on `AUDIO_ADAPTER_WHISPER_BINARY`/
  `AUDIO_ADAPTER_WHISPER_MODEL` env vars and skips cleanly (not a failure) when unset/absent — it is
  skipped in this repo's own dev environment as of authorship. A removed Windows engine's
  platform-gated behaviour (unavailable off Windows) is tested directly; its real `powershell.exe`
  path is untestable from a Mac.
- `tests/test_vocabulary.py` — internal consistency of `vocabulary.py`'s `TOKENS`/`PHRASES` tables
  and its helpers. Cannot assert equality against `body-layer`'s/`aircraft-layer`'s token tables
  directly (module independence) — see that test module's own docstring.
- `tests/test_command_matcher.py` (Slice 3 Stage 2) — `match_transcript`: exact hits across token
  families, verb-anchor rejection, the separation check on a measured genuine tie, legal/illegal
  bearing outcomes, and the derived `VERB_ANCHOR_WORDS`' coverage of alternate spellings
  (`"never mind"`, `"hey petrovich"`) that a hand-copied verb list would have missed. Plus
  `test_free_speech_guard_sentences_never_resolve_to_a_command` (`[[BL-17]]` D9), reading
  `vocabulary.FREE_SPEECH_GUARD`.
- `tests/test_command_matcher_rules.py` (`[[BL-17]]` D8) — the rule branch itself: a match, the
  widened verb-anchor set (`"turn"` only anchors once a rule using it is active), ambiguity
  between two colliding rules, and that an active rule changes nothing about an existing legacy
  match or the free-speech guard.
- `tests/test_rule_patterns.py` (`[[BL-17]]` D7-D9) — grammar parsing (literal/optional/slot/
  word-set, bad-grammar/unknown-slot-type errors), each slot type (`angle`/`heading`/`oclock`,
  including `heading`'s 360->0 normalisation and "no checksum" case), sample generation, and
  `compile_rules`'s three collision passes.
- `tests/test_rules_api.py` (`[[BL-17]]` D1/D2) — `PUT /rules` against a real `TTSAdapterServer`
  (acceptance, bad grammar, a legacy collision, malformed-body 400s) and the `X-Rules-Version`
  header's absent-then-present-then-stable behaviour on `GET /transcripts/poll`.
- `tests/test_server.py` — `POST /speak` against a real `TTSAdapterServer` with recording
  `TTSEngine`/`AudioSink` doubles, direct structural copy of
  `aircraft-layer/tests/test_text_push_api.py`'s pattern (valid speak, urgent-flag threading,
  missing/invalid/empty `text`, non-bool `urgent`, non-JSON body, synthesis failure -> `503`,
  delivery failure -> `500`, unknown path -> `404`) plus (Stage 3 follow-up) `POST /stop`: a
  successful interrupt (`sink.interrupt()` called, nothing synthesized/delivered) and an interrupt
  failure -> `500`.
- `tests/test_transcribe_api.py` (Slice 3 Stage 3) — `POST /transcribe`/`GET /transcripts/poll`
  against a real `TTSAdapterServer` with a recording `STTEngine` double (never a real whisper-cli
  binary) — `command_matcher.match_transcript` itself runs for real against whatever text the
  double returns, so these tests exercise the real match path. Covers the round trip (matched
  command, non-command speech with a null token), drain-on-poll (empties after one poll, two
  transcribes before a poll both survive), the optional-`stt_engine` gate (`503`/always-empty-poll
  when unset), a recognition failure (`503`, never enqueued), and the same
  missing/invalid-base64/empty-decoded/non-JSON `400` cases `test_server.py`'s `/speak` covers for
  its own base64 field.
- `src/audio_adapter/__main__.py`'s CLI wiring (`argparse`, `main()` itself) has **no automated
  test** — a live-process entrypoint, same untested-by-design posture as
  `aircraft-layer/src/collector/__main__.py`'s and `body-layer/src/body.py`'s own `main()`s.
  Verified manually via the `curl`/`afplay` command above. **`LocalPlaybackSink` used to live in
  that same file and inherited this exemption by co-location, not by actually being untestable**
  (review, `plans/inbound-speech/plan.md` Stage 3 follow-up, 2026-09-20) — it is ordinary
  deterministic class logic, the same shape as `AudioPlaybackSender.interrupt` on the
  aircraft-layer side, which *is* tested. Moved to its own module (`src/local_playback.py`) with
  its own test file specifically so this doesn't recur: an entrypoint's "no automated test"
  exemption covers the CLI wiring genuinely tied to a live process, not every class that happens to
  be defined next to it.
- `tests/test_capture_loop.py`, `tests/test_audio_capture.py`, `tests/test_ptt_source.py`,
  `tests/test_transcribe_client.py` (Slice 3 Stage 4) — the loop against fake PTT/recorder/sink
  (both rejections, both failure paths, shutdown, and a PTT failure propagating); the gate and the
  peak/duration measurement against synthesized WAVs; the winmm button decode against a fake
  `winmm` — **the bit arithmetic is the piece tested hardest precisely because a one-off in it
  still produces plausible-looking probe output and only shows up as "the button I bound does
  nothing", on Windows, in flight**; and the transcribe client against a real loopback server, the
  same posture `test_aircraft_client.py` uses. `SoxRecorder` against a real microphone is not
  automated — there is no device in CI and nothing to assert about what it heard.
- `tests/test_local_playback.py` (Stage 3 follow-up; extended `plans/
  audio-adapter-os-independent/plan.md` Decision 2/6) — `_InFlightTracker` directly (no threads, no
  subprocess: `start`/`interrupt`/`finish` called by hand to reproduce the exact interleaving that
  broke the first version of this fix — a second `interrupt()` against a second in-flight process
  landing before the first process's own `finish()` runs) plus `LocalPlaybackSink` against a fake
  `_PlaybackProcess` double (success, genuine non-zero exit → `AudioDeliveryError`, missing binary
  → `AudioDeliveryError`, an interrupted `deliver()` completing cleanly instead of raising, and two
  concurrent `deliver()` calls each surviving their own interrupt). `_WinsoundLocalSink` (the
  Windows sink) is tested the same way, against a fake `_WinsoundLike` double injected via its own
  `winsound_api` constructor param — no real `winsound` call, no real Windows machine, mirroring
  `ptt_source.py`'s fake-`winmm` precedent: `play_async`/`purge` recorded, `interrupt()` releasing
  one or two in-flight waits without raising, a `play_async` failure raising `AudioDeliveryError`,
  and the real off-Windows `_RealWinsound` stand-in (raises `RuntimeError`) exercised directly.
  `make_local_sink`'s platform dispatch is tested by monkeypatching `sys.platform`.

## Structure

- `src/tts_engine.py` — `TTSEngine` protocol + `PiperEngine` (`plans/
  audio-adapter-os-independent/plan.md`), the one synthesis implementation this subproject ships —
  a pure stdlib HTTP client for Piper's own independently-started `piper.http_server`, plus the
  outage-announcement `healthy`/`down` state machine (Decision 3's amendment). `MacSayEngine`
  (macOS `say`) was removed entirely when this landed.
- `src/server.py` — `TTSAdapterServer`, the `POST /speak` HTTP server, plus (Slice 3 Stage 3)
  `POST /transcribe`/`GET /transcripts/poll` and (Stage 3 follow-up) `POST /stop`. Target-agnostic
  for outbound: always synthesizes via a `TTSEngine`, then calls one `AudioSink.deliver` — never
  knows whether that sink plays locally or forwards to the aircraft layer. `AudioDeliveryError` is
  the one exception type every `AudioSink` implementation raises on failure, keeping the sink
  contract uniform across targets. `POST /transcribe` decodes a base64 WAV (same shape
  `aircraft-layer`'s `POST /audio/play` established), runs `STTEngine.transcribe` then
  `command_matcher.match_transcript`, and enqueues one `transcript_queue.TranscriptEvent` — never
  the audio, a WAV path, or the engine name. `stt_engine`/`transcript_queue` are optional
  constructor params (`stt_engine=None` is the default): without a configured engine, `/transcribe`
  answers `503` and `/transcripts/poll` always drains an empty `TranscriptQueue`, the same
  "optional collaborator, 503 when absent" posture `aircraft-layer/src/api/server.py`'s own
  optional senders use. `POST /stop` (`plans/inbound-speech/plan.md` Stage 3 follow-up) reads no
  request body and never synthesizes — it is the interrupt-only counterpart to `/speak`, calling
  `sink.interrupt()` directly (the `AudioSink` protocol's second method, alongside `deliver`) and
  answering `500` if that raises `AudioDeliveryError`, `200 {"ok": true}` otherwise. This is what
  lets `body-layer`'s `stop_talking` token interrupt playback and say nothing, rather than needing
  to push a new audio line just to reach the interrupt mechanism. **`PUT /rules`**
  (`plans/speech-rules/plan.md` D1/D2, `[[BL-17]]`) — body-layer pushes its full `(id, pattern,
  category)` rule set (`{"version", "rules": [{"id", "pattern", "category"}]}` — `category` added
  D16/Stage 3b, a required field, same 400 shape as `id`/`pattern`); this handler parses and runs
  the collision check (`rule_patterns.compile_rules`, which never reads `category` — it is
  attached to each accepted `CompiledRule` afterward) and swaps the result into a shared
  `rule_patterns.RuleRegistry` with one assignment, answering `{"version", "accepted", "rejected"}`.
  `GET /transcripts/poll` gains an `X-Rules-Version` header (the registry's current `version`,
  absent until the first successful push) so body-layer can detect an adapter restart or a failed
  push and re-push on the next poll. `match_transcript` is called with `rules=registry.rules`
  here, so the same registry governs both recognition and matching.
- `src/transcript_queue.py` (Slice 3 Stage 3) — `TranscriptEvent` (the seven-field row) +
  `TranscriptQueue` (`push`/`drain_all`), a bounded FIFO mirroring `aircraft-layer/src/collector/
  cache.py`'s `F10CommandQueue` shape and reasoning almost exactly — two transmissions landing
  inside one body-layer poll interval must both survive, so a single-slot "latest" cache would be
  wrong here too.
- `src/aircraft_client.py` — `AircraftLayerClient` (thin `POST /audio/play` HTTP client, base64
  WAV + `urgent` flag; `stop_audio()`, Stage 3 follow-up, is its `POST /audio/stop` sibling, no
  request body) and `AircraftLayerAudioSink` (the `--target aircraft-layer` `AudioSink`
  implementation — `interrupt()` wraps `stop_audio()`'s `AircraftLayerError` into
  `AudioDeliveryError`, exactly as `deliver()` already does for `play_audio`). This is
  `audio-adapter`'s own, independent copy of the same shape `body-layer/src/aircraft_client.py`
  already has — not an import of that module, since `audio-adapter` must stand alone per root
  `CLAUDE.md`'s module-independence rule.
- `src/audio_adapter/__main__.py` — CLI entrypoint (`python -m audio_adapter`;
  `--host`/`--port`/`--target local|aircraft-layer`/`--aircraft-layer-url`/`--piper-url`/
  `--piper-voice`/`--debug`, plus (Slice 3 Stage 3) `--whisper-binary`/`--whisper-model`).
  `--piper-voice` replaces the old macOS-only `--voice` (`plans/audio-adapter-os-independent/
  plan.md` Decision 4) — Piper's `"voice"` is a model filename sent on every `/synthesize`
  request, not a system voice list, so it has no equivalent meaning. Lives in its own
  `audio_adapter/` package (unlike the flat top-level modules below) purely so
  `python -m audio_adapter` works — `tts_engine.py`/`server.py`/`aircraft_client.py`/
  `local_playback.py` stay flat top-level modules on `src`'s `pythonpath`, imported directly by
  both this entrypoint and the test suite. `--whisper-model` (no default — omitted means no
  recogniser configured, a true no-op) wires a `WhisperCliEngine` using Stage 1's settled config,
  `vocabulary.to_prompt()` biasing and never `--grammar`.
- `src/local_playback.py` (Stage 3 follow-up, extracted from `__main__.py`, review 2026-09-20;
  gained the Windows sink `plans/audio-adapter-os-independent/plan.md` Decision 2/6) —
  `LocalPlaybackSink`, the macOS/Linux `--target local` `AudioSink` implementation (`afplay` on a
  temp WAV file, run via `Popen` rather than the blocking `subprocess.run` this class started with
  — `interrupt()` needs a live reference to the in-flight process to `kill()` it), plus
  `_InFlightTracker`: the interrupted-vs-failed bookkeeping `deliver()` needs, since killing
  `afplay` leaves a non-zero return code indistinguishable from a genuine crash. Tracks every
  interrupted process **by identity** (`id(process)`, in a `set`) rather than in a single slot —
  the single-slot version of this fix had a real concurrency bug (`ThreadingHTTPServer` allows two
  `deliver()` calls in flight at once; a second `interrupt()` could clobber the first's pending
  entry before its own `deliver()` had read it, making a genuine kill misread as a real failure and
  500 the in-flight `/speak` call). `LocalPlaybackSink.__init__` takes an injectable `spawn`
  callable (default: real `Popen`) specifically so tests can drive this logic with a fake
  `_PlaybackProcess`, no real `afplay` involved. **`_WinsoundLocalSink`** is the Windows
  counterpart, a hand-synced copy of `aircraft-layer`'s `_WinsoundPlayer` pattern (module
  independence forbids importing it) — no `_InFlightTracker` equivalent needed, since
  `winsound.PlaySound` has no subprocess exit code to disambiguate a deliberate stop from a real
  failure, just an `Event.wait()` that either times out or is released early by `interrupt()`.
  Injectable `_WinsoundLike` (`play_async`/`purge`), real on Windows, `RuntimeError`-raising
  elsewhere — same static `sys.platform == "win32"` guard `audio_sender.py`'s `_WinsoundPlayer`
  uses, for the same `mypy --strict` reason. **Known, accepted limitation**: `winsound`'s single
  global sound slot means a second overlapping `deliver()` silently cuts off the first on Windows,
  unlike `afplay`'s independent processes — accepted because `--target local` is the dev-only
  path, never the live-cockpit path. `make_local_sink()` is the platform-dispatching factory
  `__main__.py` calls instead of hardcoding either sink.
- `src/ptt_source.py` (Slice 3 Stage 4) — `PTTSource` protocol (`is_down() -> bool`) plus the
  `winmm.dll` binding (`JOYCAPSW`/`JOYINFOEX`, `enumerate_devices`, `read_button_mask`) and two
  implementations: `JoystickPTT` and `KeyTogglePTT`. `tools/probe_joystick.py` imports this same
  binding rather than carrying its own copy — a probe that vouches for a mechanism must be using
  it. **Button numbers here are 0-based, as `joyGetPosEx` reports them; DCS's binding UI numbers
  from 1**, so the probe's button 7 is DCS's "JOY_BTN8". `load_winmm()` raises off Windows rather
  than degrading, and `JoystickPTT` polls once at construction so a bad device id fails at startup
  instead of when the player first presses to talk.
- `src/audio_capture.py` (Slice 3 Stage 4) — `SoxRecorder` (start/stop, one clip per press;
  `sox_binary` is overridable via `--sox-binary`, because `PATH` cannot be trusted — a Windows
  Python launched from WSL inherits WSL's `PATH` and cannot find an installed, working sox),
  `ClipGate` (duration and peak only — the real judgement is downstream in `command_matcher` and
  body-layer's bands), and `wav_peak_and_duration`. **sox rather than the planned ffmpeg**: every
  Windows-specific detail here (the `waveaudio` driver, the device substring, the 1024-byte buffer
  that stops a terminate from discarding 0.256 s, the `--ignore-length` header repair) was already
  learned by `tools/record_corpus.py` against the user's own headset. `FRONT_LATENCY_S` records the
  measured ~0.14 s device-open cost at the front of every clip and why it is not corrected yet.
- `src/capture_loop.py` (Slice 3 Stage 4) — `CaptureLoop`: PTT edges in, posted clips out, with
  every collaborator injected so the sequencing is testable without a microphone, a joystick or a
  network. Capture and send failures come back as `CaptureEvent`s rather than exceptions — one bad
  clip must cost one command, not the capture process, since the player is flying. A `PTTSource`
  that raises is the exception: a dead talk control must not look like silence.
- `src/transcribe_client.py` (Slice 3 Stage 4) — `TranscribeClient`, the capture process's one
  outbound call. Deliberately the mirror of `aircraft_client.py` (the audio direction that already
  existed) rather than a second transport idiom. Its 30 s timeout is not a copy slip: whisper runs
  synchronously inside `POST /transcribe`, so the response waits for a real transcription.
- `src/audio_adapter/capture.py` (Slice 3 Stage 4) — the `python -m audio_adapter.capture`
  entrypoint. CLI wiring only, same untested-by-design posture as `__main__.py`.
- `src/stt_engine.py` (Slice 3 Stage 1) — `STTEngine` protocol + `WhisperCliEngine` +
  the mirror image of `tts_engine.py`. See "Tech stack" above for the
  unverified-CLI-contract caveat.
- `src/vocabulary.py` (Slice 3 Stage 1) — the 15-token scan/watch/cancel command vocabulary, a
  **deliberate hand-synced duplicate** of `body-layer/src/belief/crew_console.py`'s
  `_RELATIVE_SCAN_TOKENS`/`_BEARING_SCAN_TOKENS` and `aircraft-layer`'s `ALLOWED_COMMANDS` —
  `audio-adapter` cannot import either (module independence). `TOKENS`, `PHRASES` (several spoken
  phrasings per token), and helpers (`spoken_phrases`, `token_for_phrase`, `to_gbnf` for
  whisper.cpp's `--grammar`). Keep in sync with those two sources by hand; there is no automated
  check tying the three together.
  **The whisper prompt is in sync with this file by construction, and that is a rule** (user
  direction, 2026-10-23): `to_prompt()` carries every word of `recognised_words()` — every
  `PHRASES` word plus every slot table — and `test_vocabulary.py` fails if any word is missing or
  the prompt outgrows whisper's 224-token cap. **At runtime the rule words are added on top, and
  `whisper_prompt.fit_prompt` fits the result** (`[[BL-B130]]`, 2026-12-17): tokens counted the way
  whisper.cpp counts them, from the `--whisper-model` file's own vocabulary. **Since `[[BL-B175]]`
  (2026-12-18) the first pass never carries the IRSA alphabet** (letters get the targeted second
  pass, `src/second_pass.py`); over budget, words used only by rules of a mode Petrovich is not in
  (body-layer's poll `?modes=`, a rule's `mode` from its category) are left out first, most tokens
  first, and the prompt is never reordered (reordering measured worse, 2026-11-18). Still over in
  some mode combination, `PUT /rules` answers `prompt_truncated` and body-layer speaks "Action file
  error." Before this, a 200-*word* guard let
  a ~236-token prompt through silently and whisper cut "scan ahead" off the front. So a new command or slot word goes into these tables,
  never only into `command_matcher.py` or body-layer, or whisper is never biased toward it. Before
  2026-10-23 the prompt sampled 24 of 66 tokens' phrasings and missed silence, engage, set target,
  describe and every slot word — the cause of "violence"/"same ahead" in the speech logs.
  **`turn_heading_relative` moved out of `TOKENS`/`PHRASES` in `[[BL-17]]` Stage 2** — it is a
  rule now (`config/rules/flight.lua`, body-layer), matched by `command_matcher.py`'s own rule
  branch, not this table. `FREE_SPEECH_GUARD` (D9) is a representative set of ordinary sentences
  that must never resolve to a command, read by both a dedicated test and the rule-push collision
  check — not a second copy of `test_command_matcher.py`'s full adversarial fixture list.
  `recognised_words`/`to_prompt` both take an optional `extra_words` iterable (D10) — the active
  rule set's own words, appended after this vocabulary's.
- `src/second_pass.py` (`[[BL-B175]]` C, `plans/bl-b175-whisper-vocabulary/plan.md`) — the
  targeted re-listen inside `/transcribe`: when pass 1 matched a rule with a letter slot (T1), left a
  letter or number slot missing (T2), or its best step-4 candidate is a letter rule (T3), the clip is
  decoded again with that rule's fixed words plus the IRSA and/or digit words only
  (`STTEngine.transcribe(wav, prompt=...)`). Pass 2 is used only if it matches the same rule
  completely; otherwise pass 1 goes out unchanged. `--clip-log` rows carry it as `second_pass`.
- `src/template_pick.py` (`[[BL-B174]]`, `plans/bl-b174-brain-template-pick/plan.md`) — step 4
  of `[[BL-B173]]`'s voice order: when nothing resolved, no partial and no tie, `build_candidates`
  offers up to 8 command lines for the brain's small model — rule patterns laid over the clip
  (`align_pattern` with every fixed word allowed to miss) and phrase sound templates
  (`rank_sound_candidates(require_anchor=False)`), filtered by length and score. Values only as
  step 1 read them; an unheard value travels as a partial ("say again <part>"); an unheard
  opening word set (`<verb:turn|fly>`) becomes one line per alternative; handover is never
  offered. `match_transcript` puts them on `MatchResult.pick_candidates` and the poll row.
- `src/rule_patterns.py` (`plans/speech-rules/plan.md` D7-D9/D13-D15, `[[BL-17]]`) — the
  adapter-side half of spoken-commands-as-Lua-rules: pattern grammar v1 (a literal word,
  `[optional]` groups, `<name:type>` typed slots, `<name:w1|w2>` word-sets), the slot-type
  registry (`SLOT_TYPES`: `angle`, `heading`, `oclock`, `quantity` (natural number words, Stage
  3a), `speed_target` (the `{kind: max}`/`{kind: number, value}` union) — `bearing` is
  deliberately unbuilt, see this module's own docstring), `parse_pattern`/
  `match_pattern_with_ratio`/`match_pattern` (full-consumption; a `LiteralElement` tolerates a
  `_WORD_REPAIR_FLOOR`-or-better mis-transcription since Stage 3a's D13, a `SlotElement`/
  `WordSetElement` never does — E12), `generate_samples`/`_perturbed_sample` (for the collision
  check, the latter probing one near-miss literal substitution per rule, D13's widened D9),
  `rule_anchor_words`, and `compile_rules` (parses + the three-pass collision check: rule×rule,
  rule×legacy — both now also run the perturbed sample — the free-speech guard). `RuleRegistry`
  is the one shared holder `server.py` and the whisper prompt provider both read; `RuleRegistry.
  swap(rules, version)` is the one call that updates `rules`/`version`/`anchor_words` together
  (D15: `anchor_words` computed once here, not per transcript). `CachedRulePromptProvider`
  rebuilds the whisper prompt only when `registry.version` changes (D15). **Never imports
  `command_matcher`** — the rule×legacy check takes a `legacy_probe` callable injected by the
  caller (`server.py`'s `_legacy_probe`), specifically to avoid a cycle with `command_matcher.py`'s
  own import of this module (D8's rule-matching branch); `_WORD_REPAIR_FLOOR` itself lives in
  `vocabulary.py` for the identical reason (both modules import it from there).
- `src/command_matcher.py` (Slice 3 Stage 2, `plans/inbound-speech/plan.md` Decision 4 REVISED) —
  the transcript -> candidate-token matcher: normalise (`vocabulary.normalize_for_match`) -> verb
  anchor (`VERB_ANCHOR_WORDS`, derived from `vocabulary.PHRASES`, not hand-copied) -> bearing slot
  (`vocabulary.parse_bearing`) or phrase match (`vocabulary.normalized_phrase_index`) -> separation
  check. `match_transcript(text, rules=None, anchor_words=None) -> MatchResult` (`token`,
  `match_ratio`, `verb_anchored`, `ambiguous`, `slots`) is everything this subproject hands
  body-layer about one transcript — `VERB_FLOOR`/`MATCH_FLOOR`/`SEPARATION_MIN` are the matching
  constants (behaviour constants — `ACT_FLOOR`/`CONFIRM_FLOOR`/etc — live in body-layer's
  `belief.voice_commands`, per
  the plan's constant split). Wired into `POST /transcribe` as of Slice 3 Stage 3 (`server.py`
  above) — Stage 2's own tests still exercise it directly, and body-layer's `!voice` REPL harness
  is still how a developer drives the act/confirm/say-again pipeline without a real WAV.
  **`rules` (`[[BL-17]]` D8)** — an immutable `tuple[rule_patterns.CompiledRule, ...]`, `None`/`()`
  behaving exactly as before (Stage 1b's own acceptance test: the whole existing suite passes
  unchanged with no rules pushed). Rule matching runs after the wake word/HVRT bare words,
  widening `VERB_ANCHOR_WORDS` with each active rule's own first literal
  (`rule_patterns.rule_anchor_words`) for the legacy pipeline's own anchor gate. **Since Stage 3a
  (D13) it is no longer an early return**: the legacy pipeline (`_match_legacy`, extracted from
  `match_transcript`'s own pre-D13 body) always runs too, and when both resolve, the
  higher-`match_ratio` one wins unless the gap is under `SEPARATION_MIN`, in which case the result
  is `ambiguous=True` — the same disposition two legacy phrases at a near-tie already get (E3),
  applied one level up. `anchor_words` (D15) lets the caller pass a precomputed
  `rule_anchor_words(rules)` (`server.py`'s own `RuleRegistry.anchor_words`, refreshed once per
  `PUT /rules` rather than once per transcript); omitted, it falls back to computing it here.
  **When nothing matches as heard (`[[BL-B166]]`, `[[BL-B171]]`)** the order is: a rule's *likely*
  template (`rule_patterns.likely_match` — one fixed word may be mis-heard, values strict; long
  rules need two fixed words heard, short ones `LIKELY_SHORT_FLOOR`), then a rule *partial*
  ("say again heading"), then a phrase-table command *by sound* (`_sound_phrase_match` — an exactly
  heard non-number word anchors, the rest scored by `vocabulary.sound_key`; numbers never by sound,
  a clock hour by `consonant_skeleton`; ≥ `SOUND_PHRASE_FLOOR`). `MatchResult.match_step` names the
  step (`exact`/`likely`/`sound`) and a step-3 tie between different commands carries
  `alternatives` for body-layer's "which one?".
- `tools/stt_bench.py` (Slice 3 Stage 1) — the recognition bench, and the whole slice's stop/go
  gate. Runs whisper.cpp plain and with `--prompt` (and with `--grammar` behind `--with-grammar`) over
  a recorded corpus of the user's own voice, reporting top-1 token accuracy, every confusion pair
  with sample misheard text, and the confidence distribution split by correct/incorrect —
  deliberately not just a single accuracy number, since the user did not set a pass bar in advance
  (`plans/inbound-speech/plan.md` settled decision 2) and needs to judge "would I fly with this?"
  from concrete evidence. See its own module docstring for the corpus directory layout and
  recording instructions (`--list-prompts` prints exactly what to say for every token). Not part of
  the mandated `ruff`/`mypy`/`pytest` commands above (a `tools/` script, matching
  `world-model/tools/`'s role) but checked individually the same way.
- `tests/` — automated tests per "Testing" above.
- `research/` — dated Investigator findings (`2026-09-17-tts-audio-transport-recon.md` and its
  addenda), per the format in `docs/concept/WORLD_MODEL_BUILDER.md`.
