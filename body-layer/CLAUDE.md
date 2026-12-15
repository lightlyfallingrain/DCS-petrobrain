# body-layer/CLAUDE.md

Subproject instructions for the Body Layer. Augments root `CLAUDE.md` — read that first for
overall Petrobrain architecture; this file adds stack/testing/structure specifics that apply
only within `body-layer/`.

See `plans/body-layer/plan.md` for the full architecture (scope/boundaries, the brain-facing
API design, the data model, BL-x milestones) and `plans/pb1-perception-logger/plan.md` for the
concrete plan this subproject's first code was built against. See
`aircraft-layer/CLAUDE.md`/`WORKFLOW.md` for the sibling subproject this one is a network client
of.

## What this is

The deterministic process that owns Petrovich's belief state — contacts, attention, mission
phase, events, spatial semantics — sitting between the brain (`brain-layer/`, an HTTP peer as
of `plans/brain-layer/plan.md`'s BR-1 Stage 1) and the aircraft layer (DCS I/O). BL-0/BL-1
built the tier-independent perception scaffolding
(`PerceptionSource` interface, bearing/range/LOS geometry, a replay harness, an aircraft-layer
HTTP client, a text-only logger) plus its one concrete `PerceptionSource`,
`HybridPerceptionSource` — a live-DCS spike (`plans/pb1-perception-logger/plan.md` stage 1,
`aircraft-layer/research/2026-09-08-pb1-live-spike-results.md`) found every native geometry
channel dead and one real detection-existence channel (HelperAI's `list_indication`) alive, so
this is a hybrid design (real detection gate + `LoGetWorldObjects`-derived geometry via
`perception.association`), not a choice between two originally-anticipated tiers.
**Current BL-x milestone status: see `ROADMAP/`** (this directory) — one file per entry, indexed by
`ROADMAP/body-layer-roadmap.md`; `ROADMAP.md` itself is a four-line pointer. Not this file — status
changes faster than this doc gets touched.

**The surface is *commands*, not "F10 commands."** `CrewConsole.handle_command`
(`plans/voice-command-completeness/plan.md` Stage 1, renamed from `handle_f10_command`) is the
single dispatcher for every player-issued command token, reached from two input surfaces: a
spoken voice command and a committed confirm-band answer. The F10 radio menu was a third, legacy
transport into that dispatcher — removed entirely by `BL-B96`
(`plans/default-crew-pipeline/plan.md`); voice is now the only player-command transport.

## Tech stack

- Python 3.11+, fully type-hinted, `mypy --strict` (`pyproject.toml`). Stdlib for almost all of
  body-layer's own code (`urllib.request` for the aircraft-layer HTTP client, `json`, `math`),
  consistent with `aircraft-layer/`'s and `world-model/`'s dependency policy. The one genuinely
  transitive dependency (`pyproj`, see next point) comes in through world-model's `query`
  package and the shared `dcs_coords` library (`dcs-coords/`, moved out of world-model's own
  `src/coordinates/` by `plans/hq-chart-layers/plan.md` Stage 1). **`lupa` is the one direct,
  non-transitive dependency this subproject
  declares** (`[[BL-17]]`, `plans/speech-rules/plan.md`, U7 — user-approved 2026-11-17): rule
  files (`config/rules/*.lua`) run inside a sandboxed Lua 5.4 interpreter, the deterministic
  "fixed wording" fast path for spoken commands. `src/rules/sandbox.py` is the only module that
  imports it; everything else in `src/rules/` sees plain Python types. Pinned to the exact
  version verified in `research/2026-11-17-lupa-sandbox.md`.
- **World-model seam: in-process Python import, not HTTP** (`plans/body-layer/plan.md` §1,
  narrowed to "same box always" by `plans/pb1-perception-logger/plan.md` decision 3). `mypy_path`
  and `pytest`'s `pythonpath` both include `../world-model/src` and `../dcs-coords/src` alongside
  this subproject's own `src`, so `perception.geometry` can
  `from query.describe import describe_position` directly.
  If body-layer is ever run on a box that did not build the world-model `.sqlite` it reads, the
  user is responsible for copying the built file over manually — not a sync mechanism this
  subproject implements.
- **Aircraft-layer seam: real HTTP, always** — `aircraft_client.AircraftLayerClient` polls
  `GET /telemetry/latest`, `GET /world_objects/latest`, and `GET /petrovich_indication/latest`
  over the LAN, since aircraft-layer/DCS may be a different box than body-layer (unlike the
  world-model seam above).
- Formatter/linter: `ruff format` / `ruff check`.
- Test runner: `pytest`.

## Commands

```sh
ruff format body-layer/src body-layer/tests   # format
ruff check body-layer/src body-layer/tests    # lint
cd body-layer && .venv/bin/mypy src            # type check (strict) -- CWD-only config discovery, see below
pytest body-layer/tests -q                     # test
```

**`mypy` must run from inside the subproject.** Its config discovery is CWD-only, so
`mypy body-layer/src` from the repo root silently drops `strict` and the CWD-relative `mypy_path`
(root `CLAUDE.md`, "Subprojects"). Measured on world-model, 2026-10-09: the root form reports a
phantom `scipy-stubs` import error on a tree that `cd world-model && .venv/bin/mypy src` calls
clean. All five subprojects carried the broken form until then; `brain-layer/CLAUDE.md` did not,
which is the shape to match.

**mypy config discovery is CWD-only, and `--config-file` alone does not fix it**:
`mypy_path` in `pyproject.toml` is itself resolved relative to the working directory the
`mypy` process is run from, not relative to the config file's location. Running
`mypy body-layer/src` (or even `mypy --config-file body-layer/pyproject.toml body-layer/src`)
from the repo root fails with `import-not-found` on the `world-model` seam import even
though the code is correct. The only correct invocation is `cd body-layer && mypy src`.

Run a single test: `pytest body-layer/tests/test_file.py::test_name -q`.

**Running the live logger** (`src/body.py`'s `main()`): `src` isn't installed as a package,
same non-optional-`PYTHONPATH` situation as `aircraft-layer`'s collector (see its `WORKFLOW.md`).
**Must use `body-layer/.venv`'s interpreter, not the system/plain `python`** — the world-model
seam pulls in `pyproj`, which is only installed in this subproject's own venv (see
`## Tech stack` above on why that dependency exists). **Also requires a resolved theatre and
world-model store** (PB-1.5, widened by the multi-theatre-afghanistan plan's Stage 5):
`NakedEyePerceptionSource`'s terrain line-of-sight gate needs a built world-model region
`.sqlite` to run at all, per `docs/concept/PETROBRAIN_RUNTIME.md`'s naked-eye section and the
world-model seam note above — there is no default and no way to run the logger without one.
The usual way: `--world-model-dir DIR` alone — the theatre is read from DCS's mission-start
event (the collector's latest one at startup, then each mission (re)start) and the store
resolved as `DIR/<theatre.lower()>-full.sqlite` then, by `body._maybe_switch_theatre`; until DCS
has named a theatre, body-layer sits in the loud refusal mode described under "Theatre
switching" below. The explicit alternative is `--theatre`/`--world-model-db` together (needed
for small test regions like `latakia-20km`/`gemerek-20km`). Mission phase (`get_situation`'s
`mission_phase` fact) comes from the per-mission route/reading path instead (`BL-15` Stages 5-6,
U4) — there is no separate startup flag for it; that path is driven by `--mission-interpreter-url`
(mission-interpreter's MI service, `mission-interpreter/RUN.md` §3b), omitted by default (a true
no-op). With it given, `MissionInterpreterClient` (`src/mission_reading_client.py`) fetches this
mission's `.miz` from the collector and talks to the MI service on a background thread every DCS
mission start; `belief/briefing.py`'s `BriefingState`/`advance_briefing_state` is the single
construction site for the resulting phase ("Briefing ready." / "Mission questions, commander." /
"Unable briefing."), gated the same way as `drain_config_error`. Giving neither `--world-model-dir` nor the pair, a
`--world-model-dir` that is not a directory, or a `--world-model-db` built for a different
theatre than `--theatre`, is a startup error (`parser.error`), not a silent default or a
wrong-projection run. From `cd body-layer`:

```sh
PYTHONPATH=src:../world-model/src:../dcs-coords/src .venv/bin/python -m body --aircraft-layer-url http://<aircraft-layer-host>:7791 --audio-adapter-url http://127.0.0.1:7795 --world-model-dir <dir-of-full-theatre-stores>
```

(Or `source .venv/bin/activate` first, then drop the `.venv/bin/` prefix.) Plain `python -m
logger` (no venv) fails with `ModuleNotFoundError: No module named 'pyproj'` once it reaches the
world-model import chain.

Omitting `../dcs-coords/src` from `PYTHONPATH` fails immediately at startup with
`ModuleNotFoundError: No module named 'dcs_coords'` (`perception.association`'s direct import of
the shared coordinate library, `plans/hq-chart-layers/plan.md` Stage 1), not a delayed failure
once a poll needs elevation data — all three path entries are required from the first line.

**The crew pipeline is the only thing `body.py` does — there is no mode flag to select it.**
(`BL-B96`, `plans/default-crew-pipeline/plan.md`.) Both perception sources are built at
`emit_mode="every_poll"` and fed into a `belief.contacts.ContactStore` (`ingest` + `tick`) each
poll; `main()` runs that poll loop on a background daemon thread and drives the interactive
`CrewConsole` REPL over stdin in the foreground. Speech out (`POST /speak`) and speech in
(`GET /transcripts/poll`) are always on, both through one `AudioAdapterClient` built from the now-
required `--audio-adapter-url` (`parser.error` if omitted, same posture as
`--aircraft-layer-url`). The F10 radio menu and the in-cockpit text overlay — both previously
opt-in transports into the same `CrewConsole.handle_command`/speech funnel — were removed
entirely by `BL-B96`; voice is the only player-command transport and the only output channel.

`--speech-log PATH` writes one JSON line per recognised transcript: what was heard, the seven
recognition fields, and what was done about it (`act`/`confirm`/`say_again`/`fallthrough`, plus
the acted token). **It exists because an utterance matching no command was previously
unobservable** — it fell through to escalation, and the default brain client does nothing, so the
single most useful case for debugging recognition left no trace anywhere. Matched utterances are
logged too: a false fire is only findable by seeing what he actually acted on. **Defaults on**
(`DEFAULT_SPEECH_LOG_PATH`, `logs/speech.jsonl`, created if absent) even without the flag, since an
ordinary sortie is exactly when the data this log exists for gets produced — `--no-speech-log`
opts back out; an explicit `--speech-log` always wins. Unbuffered, unlike the detection trace —
speech is a handful of rows per sortie, and the row most worth having is the one immediately
before something went wrong, which a buffer would still be holding when the process was killed to
investigate.

The other per-run debug logs below (`--detection-trace`, `--group-trace`, `--slew-trace`,
`--mission-memory`, `--belief-truth-log`) default off and are a true no-op when absent.

**Voice-latency instrumentation (`plans/voice-latency-instrumentation/plan.md`).** A per-utterance
`correlation_id`, minted by `audio-adapter`'s capture process at PTT release, now rides the whole
chain: `--speech-log` rows and `--belief-truth-log`'s `kind: "speech"` rows both gain it, plus
`push_sent_wall`/`push_acked_wall`/`push_duration_s` on the latter. **`[[BL-B106]]`
(`plans/async-speech/plan.md`) moved the `push_speech` call itself, and that `time.monotonic()`
bracket, off `CrewConsole._print` and onto `belief.speech_worker.SpeechWorker`'s own background
thread** — `_print`'s speech branch now enqueues and returns immediately when `speech_worker` is
configured (`body.py`'s `main()` always builds and opens one now that speech is unconditional,
`BL-B96`); the worker times the push and deposits a result, and `CrewConsole.
drain_speech_results` (polled once per poll, same spot as `drain_events`/`drain_brain`) is what
actually calls `speech_log_sink` with those real timings, **on the poll thread** — not the worker
thread, because `speech_log_sink`'s own closure (`body._speech_log_sink`) reads poll-thread-owned
state live and is only safe to call from there. `stop_talking` and a mission restart both now
route through `speech_worker.interrupt()` rather than `speech_client.stop()` directly, falling
back to the pre-existing direct call when no worker is configured (every test that builds a
`CrewConsole` without one). The queue is bounded (`_MAX_QUEUE_LEN = 64`, FIFO, drop-oldest plus
one rate-limited `WARNING` on overflow, same shape as `aircraft-layer`'s `AudioPlaybackSender`)
so a producer bug cannot grow it without limit, but ordinary callout traffic never comes close.
**Every positional readback is deferred, not
just spoken immediately, when `CalloutScheduler.busy_until_sim` is modeled busy** — `select_target`,
~~`mark_target`~~, `step`, `follow`, `watch_nearest`/`watch_nearest_air_defence`, and the whole
`report` family: the command's own immediate, unconditional side effects (resolving a target,
registering a task) are unchanged, only the readback's *speaking* waits, and is re-rendered against
current belief at the later tick it is actually spoken (`CrewConsole._speak_or_defer`/
`drain_pending_positional_replies`, polled once per poll alongside `drain_events`/`drain_brain`).
**`mark_target` superseded 2026-12-11** (`[[BL-19]]`, `plans/set-mark/review.md` Required Fix 2):
it now dispatches through the Lua-rule engine (`config/rules/marks.lua`), which has no equivalent
to `_speak_or_defer`. Its readback is spoken in queue order instead, not deferred — accepted by
the main loop, kept from overlapping only by `SpeechWorker`'s own FIFO (`src/belief/
speech_worker.py`), not by this mechanism. Pinned by
`test_mark_rule_dispatch_is_not_deferred_by_the_busy_channel`; see `plans/set-mark/
implementation.md`'s "Known gaps".
Reduce `--latency-log` (audio-adapter, both its capture and server processes) together with
`--speech-log`/`--belief-truth-log` with `tools/join_voice_latency.py` for the joined per-utterance
timeline — see that script's own module docstring for how to read one.

Add `--detection-trace PATH` (BL-9, `plans/bl9-debug-visualization/plan.md`) to write a per-poll,
per-object naked-eye visibility-gate trace (JSONL) to `PATH` — the answer to "why did Petrovich
not see that" after a flight: which of `check_visibility`'s three gates (cockpit mask /
angular-size-or-range-cap / terrain LOS) decided each `LoGetWorldObjects` candidate's fate, at
what true range/bearing, plus (once admitted) which `Contact` it was folded into. Reduce a raw
trace with `body-layer/tools/summarize_detection_trace.py PATH` for the actual flight-debrief
table (first-admitted range per object, and the never-admitted-but-in-FOV list) — the raw JSONL is
not meant to be read directly. Defaults off, a true no-op when absent, same additive posture as
every other per-run log. Only the naked-eye channel is traced — the scope/hybrid channel has no
geometric gate chain to instrument (a real HelperAI detection either exists or it doesn't). The
join itself (`src/detection_trace_writer.py`) is the one module in this codebase deliberately
allowed to hold both ground truth and belief at once, and is read-only against `ContactStore` —
see that module's own docstring for the boundary this preserves.

`--eyesight-view` and `--pov-view` (`plans/pov-view/plan.md`, `BL-B99`) each print a live,
redrawn-every-poll ASCII debug view — `eyesight_view.py`'s top-down plan view and `pov_view.py`'s
forward-POV twin respectively — showing ground truth alongside belief (the same debug/testing/
calibration exemption `--detection-trace` relies on). `--pov-view` ignores anything outside the
player bubble. Both default off, a true no-op when absent; given together, the two frames share
one terminal's line budget and print in one combined clear-and-print cycle rather than each
assuming it owns the whole terminal.

Add `--slew-trace PATH` (`BL-B66` Stage 4b, extended by `[[BL-B80]]` v2, `plans/
9k113-sight-pointing/plan.md`) to write one JSON line per poll to `PATH`: desired (body) vs.
actual 9K113 sight aim, the simulated `SightHead`'s own world-frame state (mode, world direction,
goal, aim source), and — when `GET /sight_servo/latest` has a sample — the DCS-slave servo's mode/
error/stall status. **874/876 are no longer a position readback** (v1's `actual_*_source` column is
gone with it — those args echo the AI-axis demand, not a position, confirmed by probe runs 1-10) —
data for `[[BL-B80]]`'s rate-loop tuning, not a user-facing feature. `src/
sight_trace_writer.py` is the writer; reduce with `.claude/skills/sortie-log-triage`, which also
reads `Export.lua`'s own per-**frame** companion log (`aircraft_layer_slew_debug.flag` →
`aircraft_layer_slew_trace.log`, a different flag from the general `DEBUG` one, since this writes
every frame rather than a handful of one-shot dumps). Defaults off, a true no-op when absent, same
additive posture as every other per-run log. **v4 (2026-10-28)** adds, per row: every
`GET /sight_servo/latest` field as a `servo_<key>` column — setpoint, the ASP-17 mark
(`servo_mark_*`, the crosshair-derived body direction), `servo_mark_clipped`/`servo_field_target_*`
(v3's edge-park) and the sample's own `servo_dcs_model_time_s`; ownship position, heading,
`ownship_pitch_deg`/`ownship_bank_deg`; and `sight_fov`, the objects this poll's perception
evaluated through a sight optic and found inside its FOV (truth geometry and gate outcome, nearest
first) — what the simulated 9K113 sees. Turning it on also turns on the detection-trace collector
in memory (no detection-trace file unless `--detection-trace` is given).

Add `--expected-area-log PATH` (`plans/expected-area-look/plan.md` Pass 3) to write one JSON line
per `belief.expected_area` check *opened* (one row per poll it stays open) and one per *verdict*
`resolve_checks` reaches (`"different"`/`"same"`/`"absent"`/`"cannot_look"`, plus the relocation
flag and, for a `"cannot_look"` verdict, which clause of `area_visibility` decided it). Answers the
plan's own top-listed open risk — how often the trigger fires in flight, and whether a busy scene
crowds the hold out of the shared glass budget — which was otherwise genuinely unobservable from a
flown sortie's artifacts: `logger.debug`/`logger.info` calls at the same two points are real but go
to stderr/stdout, not a file `sortie-log-triage` can resolve and reduce, and neither
`--detection-trace`'s `DetectionTrace` (ground-truth-only by construction, no `belief/` import at
all) nor `--belief-truth-log`'s `BeliefTruthRow` (every row requires a matched ground-truth object,
which a belief-only expected-area check never has) fits this data. `src/expected_area_log.py` is
the writer, the seventh per-run JSONL log, same "additive, off by default, true no-op when absent"
posture and same unbuffered shape as `--group-trace`'s own `GroupTraceLogWriter`; reduce with
`.claude/skills/sortie-log-triage`, which also counts the merge-echo suppressions (`[[BL-B114]]`'s
own flight signal — a `"cannot_look"` verdict on an `"echo"`-kind check).

**A genuine DCS mission (re)start** (`BL-15`, `plans/bl15-mission-start/plan.md`) is detected via
the aircraft-layer's `onSimulationStart`-driven `GET /mission_start/latest` and gives belief,
mission memory, and every perception source a clean slate (`body._check_for_new_mission`/
`_reset_mission_state`) — this is what removes the old "restart body-layer between missions"
workaround.

**Theatre switching (Stage 3).** If the mission-start event's `theatre` differs from the one
currently running, `body._maybe_switch_theatre` re-resolves the store at
`--world-model-dir/<theatre.lower()>-full.sqlite` and switches to it live. The **first** event a
process sees resets nothing but is still the live mission's, so its theatre is adopted the same
way — that is how `--world-model-dir` alone gets its first store, and how an initial `--theatre`
theatre DCS disagrees with is corrected without waiting for a restart. The REPL thread follows
`ConsolePerceptionRunner.world_model_store`, never a
startup-bound path.

**On any failure to resolve the new theatre's store** — no `--world-model-dir` given, an unknown
theatre, a store that is not built, fails to open, or fails the built-region mismatch guard — the
old store is dropped (never kept running against the wrong theatre) and body-layer enters a loud
refusal mode: perception stops, and every player voice command is answered with exactly `"system
error, world model not loaded"` (user direction, 2026-10-19 — "wrong terrain model is as useless
as not terrain model" / "on error loud refusal is better") until the next mission (re)start
resolves successfully.

**Per-mission log files (Decision 5).** `--detection-trace`/`--belief-truth-log`/`--mission-memory`/
`--speech-log`/`--group-trace`/`--slew-trace`/`--expected-area-log` each roll to a *fresh* stamped filename (same
`run_log_paths` mechanism as the initial per-run stamp, `BL-11` Stage 5) on every detected mission
(re)start, not
just once at process start — a sortie that restarts the mission mid-process gets its own set of
log files per mission, the same way starting a fresh process would, rather than one file spanning
several unrelated missions.

## Tuning

**`plans/configurable-constants/plan.md`, Stages 1-2.** A curated ~15 behaviour-affecting
constants (the four `attack_run` gates, the three visibility tier radii, `SPEECH_RATE_WPS`,
`INTER_UTTERANCE_GAP_S`, `FOCUS_DWELL_S`, `SCAN_PLAN`, `IDENTITY_HALF_LIFE_S`,
`POSITION_HALF_LIFE_S`, `LOST_THRESHOLD_S`, `BEARING_SIGMA_DEG`, `LAST_I_SAW_GROWTH_THRESHOLD_M`
(`[[BL-B112]]` — the "last I saw" hedge's plausible-displacement threshold, 0.5 km by the user's
own figure), `PTT_RELEASE_DEBOUNCE_S`/`PTT_FEED_STALE_AFTER_S` (`[[BL-B133]]` — the PTT hold's
release debounce and the age past which a dead telemetry feed stops trusting a cached
`held=True` PTT reading)) resolve
through `src/tuning.py`
at **import time**, not at runtime — see that module's own docstring for why (constants bind by
value at import; a later `setattr` on the defining module never reaches an importer that already
ran).

**To override one:**

1. Copy the key you want from `config/defaults.toml` (generated, committed, documents every
   tunable constant's default/status/bounds/source) into your own `config/tuning.toml`
   (gitignored, hand-written, sparse — only the keys you change).
2. Set `PETROBRAIN_TUNING=config/tuning.toml` in the run command (an environment variable, never
   a CLI flag — a flag would be parsed after every constant has already resolved, and would fail
   silently).
3. Restart `body.py`. **Startup only, no mid-sortie reload** — a reload without re-importing
   would change `--print-tuning`'s answer and not the cockpit's actual behaviour, and several of
   these constants (the decay half-lives) integrate belief state over time, so a value changed
   mid-flight would make the observed behaviour belong to neither setting.

**A bad value warns and continues on the code default — it never refuses to start** (Decision 4
REVISED, then Decision 4a: a *missing or unreadable* named file is not fatal either, just louder,
since 100% of the file's overrides are absent rather than one key's). Every rejection — unknown
key, wrong type, out of range, an unrecognised table entry — is printed once at startup and is
always available via `--print-tuning`, which also works standalone (without
`--aircraft-layer-url`) so it can be checked without launching anything:

```sh
PYTHONPATH=src:../world-model/src:../dcs-coords/src .venv/bin/python -m body --print-tuning
```

**Regenerating `config/defaults.toml`:** never hand-edit it — `tools/generate_defaults.py --write`
regenerates it from the `tuning.*` declarations in `src/`, and
`tests/test_tuning_defaults_toml.py` fails CI if a calibration commit forgot to regenerate it.

**A cross-key coupling, not closeable by per-key bounds alone, so `tuning._check_scan_decay_
coupling` enforces it directly.** `belief.decay.py` asserts two invariants over five keys
(`perception.gaze.FOCUS_DWELL_S`/`SCAN_PLAN`/`GLASS_BUDGET_PER_CYCLE_S`,
`belief.decay.POSITION_HALF_LIFE_S`/`LOST_THRESHOLD_S`) at import time —
`BL-B110`'s `plans/expected-area-check/plan.md` Stage 1 extended this from the original three
keys/one invariant (`plans/configurable-constants/review.md`'s Required Fix 1):

- **I1 (original)**: `OBSERVED_WINDOW_S` (`len(SCAN_PLAN) * FOCUS_DWELL_S`) must stay below
  `POSITION_HALF_LIFE_S`, or the "tracked" certainty band collapses to nothing for a *quiet* scan.
- **I2 (new)**: `WORST_REVISIT_S` (`OBSERVED_WINDOW_S + GLASS_BUDGET_PER_CYCLE_S +
  n_sectors(SCAN_PLAN)` seconds of poll slack) must stay below both `LOST_THRESHOLD_S` and
  `2 * POSITION_HALF_LIFE_S`, or a flank contact (or its group) would go lost/re-form every *busy*
  glass-budget cycle, not just on a quiet sweep.

A per-key `lo`/`hi` bound cannot see either coupling on its own — `POSITION_HALF_LIFE_S`'s own
`lo=20.0` sits safely above the default `OBSERVED_WINDOW_S` (16.0), and `LOST_THRESHOLD_S`'s own
`lo=30.0` sits below the default `WORST_REVISIT_S` (32.0), each reachable by a single in-bounds
override. `tuning._check_scan_decay_coupling` is what closes this: before any of the five keys'
own accessor returns, it checks the combination the override file (plus code defaults for keys it
does not mention) would resolve to, and if either invariant would be violated, rejects every one
of the five keys the file actually sets back to its own code default — never crashes, per this
project's own tuning policy above (a bad combination warns and falls back, exactly like any other
rejected value).

## Testing

- Everything in this subproject must be testable without a live DCS session or a running
  aircraft-layer collector — this is `plans/body-layer/plan.md` §2's "hard design requirement,"
  not a nice-to-have: observations are meant to be replayable from a recorded stream. `replay.py`
  and `tests/fixtures/` exist to make that concrete from BL-0 onward.
- `tests/fixtures/` is **not** gitignored (unlike `world-model/data/`) — small, synthetic
  fixture frames are committed directly, per `plans/pb1-perception-logger/plan.md` decision 4.
  Never commit a fixture captured from a real Windows-box DCS session without treating it like a
  `world-model/data/`-class capture first (see that plan's "Risks & Unknowns").
- The aircraft-layer HTTP client is tested against a real `TelemetryAPIServer`-style loopback
  server in tests, mirroring `aircraft-layer/tests/test_api.py`'s pattern, not by mocking
  `urllib` — cheap to spin up and catches real wire-format mismatches.

## Structure

**Per-module detail lives in `docs/STRUCTURE.md`, and you are expected to read the entry for any
module before modifying it.** That file holds the *why* — decisions made, reversed and re-made with
the reasoning attached, calibration values derived twice, a formula that was shared between two
gates and had to be un-shared, a dual field that looks redundant and is not. It was split out of
this file on 2026-09-27 because it had grown to ~97KB (~24K tokens), the largest always-loaded
context item in the repo, for detail that only matters once you are inside one module.

What stays here is the map, and the invariants that someone who has *not* read the detail could
break without noticing.

### Invariants — break these and the failure is silent

- **No omniscience is structural, not a convention.** `belief/percept.py` (`Percept`/`percept_of`)
  is the boundary: belief code never sees `Observation.derived_world_position` or a DCS object id.
  `detection_trace_writer.py` is the single sanctioned exception — it may hold ground truth and
  belief at once, is read-only against `ContactStore`, and passes no ground-truth field back into
  `ingest`/`Percept`/`Contact`. Do not add a second exception.
- **The ownship-relative channel has exactly two consumers, and neither is a position.**
  `Percept.relative_direction` is exact while he is looking at the target
  (`RELATIVE_DIRECTION_SIGMA_DEG = 0.0`, attack-run §20) and is read under `belief/` only by
  `attack_run.py` (fence: `test_attack_run.py`). What `attack_run` derives from it reaches exactly
  two places: the attack-run alignment words, and — through `attack_run.seen_world_direction`,
  whose one caller is `belief/sight_head.py` — the 9K113 sight goal (BL-B80; fences:
  `test_sight_head.py`). Neither path writes `Contact` position, `PositionBelief`,
  `MissionMemory`, a `TOOL_SET` result or any other speech, and a differential test proves the
  sight path changes none of them. This is the same perception datum given a second consumer,
  not a second exception beside `detection_trace_writer.py`; a third consumer is a user decision.
  **`Percept.aim_unit_direction` (`[[BL-B67]]`) is a second field on this same boundary**, not a
  new consumer: the one cluster member nearest the sight rather than the centroid, read only by
  `attack_run.py` under the same fence, and reaching only the sight-goal path
  (`seen_world_direction(..., single_unit=True)`, the ATGM run's aim) — never guidance words,
  never a position.
- **Mechanism and calibration never share a commit.** A change to how a gate computes and a change
  to the numbers it computes against are separate commits, so a behaviour shift always has one
  attributable cause. BL-2.6 Stages 6/7 are the worked example.
- **`Contact.last_class_raw` and `Contact.classification` are both needed.** The folded best claim
  is what user-facing surfaces read; the raw most-recent string is what
  `association_over_time.py`'s spatial gate consumes, because feeding the gate the folded claim
  makes it monotonically stricter over a contact's life and it starts rejecting genuine
  re-observations. This dual field is a real readability cost, deliberately paid — read both
  docstrings before touching either.
- **A classification's `level` never decays; only its `confidence` does.** A contact identified as
  a T-72 two minutes ago does not revert to "something"; Petrovich becomes less sure of it.
- **Two `Observation`s sharing both `source` and `t_sim` may never resolve to the same contact.**
  `ContactStore.ingest` enforces it via a per-batch `claimed[(source, t_sim)]` pre-scan. It holds
  because each channel emits one observation per thing per poll — a precondition any new
  `PerceptionSource` must satisfy, not an invariant re-checked at runtime.
- **The tier → "existence/class/class/IFF" semantics reading is this project's own model, not
  verified against ED internals.** Documented so a future reader does not "correct" it toward an ED
  semantics that was never established.
- **The default optic is `UNAIDED_OPTIC` (naked eye), not binoculars.** Modelling Petrovich as
  permanently glassed-up was the single biggest source of over-detection in this channel (user
  direction, 2026-09-20). Binoculars are a deliberate, narrower, raised act.

  **The import-direction clause that used to close this bullet was deleted 2026-09-27: it described a
  constant the code no longer has, and named the direction backwards.** It read
  "`BINOCULAR_RANGE_MULTIPLIER` is declared in `visibility.py`; `optics.py` imports it, never the
  reverse." Cones slice 2A **retired** that constant — a flat range multiplier *is* the
  permanently-glassed-up model, so deleting it was the point — and doing so dissolved the real
  circular import the clause was guarding: `optics.py` now imports nothing from `visibility.py`, and
  `visibility.py` imports `Optic`/`UNAIDED_OPTIC`/`within_optic_fov` from `optics.py` as an ordinary
  top-level import. Both modules' docstrings say so. What survives is the first sentence — the naked
  eye is the default — and `/invariant-check` now holds the rest mechanically: it fails if an
  assignment to `BINOCULAR_RANGE_MULTIPLIER` reappears anywhere in `src/`.
- **New CLI flags are additive and a true no-op when absent.** Every per-run debug log flag
  (`--detection-trace`, `--group-trace`, `--slew-trace`, `--speech-log`, ...) follows this posture:
  defaults off, unchanged behaviour without it, `parser.error` for a missing companion argument.
  Keep it.
- **Everything must be testable without a live DCS session or a running collector** — `plans/body-layer/plan.md`
  §2's hard design requirement, not a nice-to-have. See `## Testing` above.
- **Module independence**: the world-model seam is an in-process import and is the sole sanctioned
  one. `belief/audio_client.py` is this subproject's own copy of a client shape rather than an
  import from `audio-adapter/`, and it stays that way.
- **No LAN message to the aircraft layer ever carries a raw flight-axis value** (`[[BL-16]]` mode
  1, Decision 23). `Export.lua`'s own `flight_control.lua` module derives every `LoSetCommand`
  write locally, from a per-frame captured cockpit arg plus the always-on wobble; body-layer only
  ever sends bounded goals and limits (`POST /command/flight_control`). Mirrors the `cockpit_
  switch`/`sight_target`/`ai_pilot_goal` channels' own posture, extended to the one case where the
  temptation to compute and send a stick position directly would be strongest.
- **Neither handover token ("you/i have controls") ever asks "confirm?"** (Decision 13, U8). A
  false takeover means Petrovich ignores the player's own physical stick; the recovery is one
  phrase that always acts (`voice_commands.HANDOVER_TOKENS`'s own floor, checked ahead of the
  ordinary `ACT_FLOOR`/`CONFIRM_FLOOR` comparison), never a second question.
- **An `axes_*` goal action never writes one of mode 2's `ai_pilot_*` one-shot transition fields,
  and vice versa.** The two modes share one `flight.*` action surface (`rules.actions._by_mode`)
  but each mode's own one-shot fields are a separate namespace on `CrewConsole`
  (`flight_control_goal_transition` vs. `ai_pilot_goal_transition`/`ai_pilot_level_flight_
  transition`/`ai_pilot_hvrt_transition`) — Co-moving row 11's leak (a stranded mode-2 one-shot
  surviving an unpark, found once mode 1 widened `has_controls` to make it reachable) is the
  worked example of what crossing that line costs; `body._apply_ai_pilot_wheel_goal`'s unparked
  branch and `body._apply_flight_control`'s own `OVERLAY` branch each clear only their own mode's
  fields, in both directions.
- **Park and unpark change the *mode* Petrovich flies through, never *who* has the controls**
  (Decision 24, U5). The only way the player gets the controls back is "I have controls," or one
  of the two forced handovers named on it (an unpark mode 1 physically cannot fly, or Lua's own
  envelope self-release) — never a bare park or unpark by itself. `belief/flight_control.py`'s own
  module-map entry above has the mechanism.

### Module map

Perception — observation *production*:

- `src/perception/source.py` — the tier-independent `PerceptionSource` protocol, plus `OwnshipState`/`Observation`. No concrete tier here.
- `src/perception/geometry.py` — bearing/range helpers; LOS is a thin wrapper delegating to world-model's own `query.line_of_sight`.
- `src/perception/association.py` — pure within-one-poll detection ↔ world-object resolution. No network I/O.
- `src/perception/hybrid_source.py` — `HybridPerceptionSource`: gates on HelperAI's real `list_indication` classification text, resolves geometry via `association`/`geometry`.
- `src/perception/visibility.py` — `check_visibility`, the naked-eye channel's four composed gates (cockpit mask, per-optic FOV, angular-radius tier, terrain LOS). (`BINOCULAR_RANGE_MULTIPLIER` is retired, cones slice 2A; per-optic magnification lives in `optics.py`.) **Heavily revised; read its entry.**
- `src/perception/optics.py` — `Optic` plus `UNAIDED_OPTIC` (the default) and `BINOCULAR_OPTIC`. The 9K113 sight is deliberately deferred to its own slice.
- `src/perception/clustering.py` — position-only resolution clustering. Separability is a 3D angle subtended at the observer compared against apparent angular size, **not** a world-space ellipse. **Read its entry before changing the predicate.**
- `src/perception/naked_eye_source.py` — `NakedEyePerceptionSource`; emits one `Observation` per *cluster*, not per candidate. `NAKED_EYE_MAX_NEW_GROUPS_PER_POLL` caps cluster admission, not per-object.
- `src/perception/gaze.py` — gaze/scan geometry helpers, incl. `legs_within_wedge`.
- `src/perception/detection_trace.py` — `GateOutcome`/`DetectionTrace`/`DetectionTraceCollector` (BL-9). One entry per `check_visibility` call. `None` default is a proven no-op.

Belief — observation *consumption*:

- `src/belief/percept.py` — `Percept`/`percept_of`, the no-omniscience boundary itself.
- `src/belief/contacts.py` — `Contact`/`SightingSpan`/`ContactStore` (`ingest`/`tick`), the append-only observation log. `tick` order is **lifecycle → classification → cardinality → attention**.
- `src/belief/association_over_time.py` — percept→contact spatial + class-compatibility gating. Isotropic and quantisation-derived. **Its entry explains why it must not share clustering's formula.**
- `src/belief/decay.py` — per-attribute half-lives and the `observed`/`tracked`/`estimated`/`lost` certainty ladder.
- `src/belief/events.py` — lifecycle/classification/cardinality event derivation, with `EVENT_COOLDOWN_S` suppression.
- `src/belief/classification.py` — the specificity lattice (`UNKNOWN`/`PRESENCE`/`CLASS`/`TYPE`) and `fold_classification`'s fusion rule: refine / reinforce / **hold** / contradict-with-lockout.
- `src/belief/cardinality.py` — `classification.py`'s deliberate twin over ED's count vocabulary; interval containment stands in for specificity level.
- `src/belief/enrichment.py` — world-enrichment orchestration (`SemanticFact`, `semantic_facts_for`, `WorldEnrichmentCache`, `relative_geometry`, `EnrichmentContext`).
- `src/belief/mission_phase.py` — mission-phase relevance (BL-7).
- `src/belief/tools.py` — the brain-facing query API's body, minus a transport; returns the `{facts, summary, phrasing_hints}` triple. Note its **absent-not-null** convention for `facts`. `attack_target_task` (BL-14) mirrors `watch_contact_task`, setting attention `"priority"` instead of `"watch"`.
- `src/belief/tasks.py` — `PendingIntent`/`TaskStore`. `TaskKind` is `"scan_area"`/`"watch_contact"`/`"attack_target"` (BL-14)/`"scan_point"` — the last three share `watch_contact`'s shape exactly (no area, no success/timeout lifecycle). `scan_point` carries a ground `point` (DCS x/z, altitude above sea level) and `radius_m`: `body._active_gaze` turns it into a fixed eye look at the point plus a `perception.gaze.SearchBox` (point ± radius across and along the line of sight, rebuilt each poll) that `_search_sweep` hands the binoculars. It competes with `scan_area` on recency, and "cancel scan" ends both kinds. Created by the `point.scan` Lua rule action; `point.sight` puts the 9K113 on the same box through `BoundedSightLook.point`/`radius_m` (`config/rules/README.md`).
- `src/belief/attack_run.py` — BL-14's alignment derivation (`plans/attack-run/plan.md`). The one other file, beside `percept.py`, allowed to mention `Percept.relative_direction` — grep-fenced, `test_attack_run.py`. Tier 1 only as of Stage 3; tier 2 is Stage 6. And `seen_world_direction`, whose one caller is `sight_head.py` (BL-B80).
- `src/belief/sight_head.py` — `SightHead` (BL-B80, `plans/9k113-sight-pointing/plan.md`): Petrovich's simulated 9K113 sight — gyro world-stabilised, gimbal-limited, slew-rate-limited — and the "Aim source" selection rule (`seen`/`held`/`belief`). Advanced once per poll by `body.py`; the real DCS sight is a best-effort slave of it, outside this process entirely.
- `src/belief/sight_effector.py` — `GuidanceUnitState` (the 9K113 lamps/switches *readback*
  only: `sight_ready`, `refresh_readback`) and `write_sight_target` (BL-B80). Switch *sequencing*
  moved out of this module to the effector engine below. `refresh_readback` reads the continuous
  feed's raw `"args"` map (Stage 4); `REQUIRED_POLLED_ARGS` is declared here, beside its readers.
- `src/belief/effector_registry.py` / `effector_sequences.py` / `effector_engine.py` (`BL-B90`,
  `plans/effector-sequences/plan.md`) — cockpit switch sequences, data-driven instead of
  hand-written write blocks. `effector_registry.load_registries_by_aircraft` loads one curated
  `config/sequences/<aircraft-dir>/effectors.toml` (joined against the raw dump
  `config/effectors-raw/<aircraft-dir>.toml`) per aircraft directory; `effector_sequences.
  load_sequences` parses that aircraft's `config/sequences/<aircraft-dir>/*.md` files into rows.
  `effector_engine.advance` runs the per-trigger queues each poll: `fire_trigger` starts/queues a
  run, a row writes unless its own effector is already observed at the target value (the implicit
  self-check — no explicit `!= on` condition needed in a sequence file for that), and a failed
  write blocks later writes to the *same* switch this poll without blocking other triggers.
  **Readback is one-shot, not a standing feed (Stage 4, "readback by need")**: a run reads its own
  `SequenceFile.read_args` (every row's effector arg, union every condition's) once via
  `AircraftLayerClient.read_args` at run start and again after each wait row, never per-row and
  never from a per-frame push. `EffectorRunState.assumed_writes` (every successful write, engine-
  wide, keyed by arg) lets a later trigger's row see an earlier trigger's same-poll write without
  rereading DCS, and makes writing the same switch twice in one file correct. An unknown self-check
  readback writes only when `EffectorDef.absolute_write` is true (confirmed only for
  `default_2_position_tumb`) — any other shape skips with a WARNING rather than risk a toggle/press
  landing the wrong way on no information.
  **A completed row speaks its own `petrovich-says` cell** (`[[BL-B119]]`,
  `plans/effector-says/plan.md`): written, or found already at its target (the self-check skip),
  never on a failed condition, an unknown-readback skip or a write that will retry.
  `advance` returns the lines on `EffectorRunState.spoken` (the engine never speaks itself) and
  `body.py` drains them once per poll through `crew_console.drain_effector_speech`, so intercom/PTT
  gating applies. The four observ/weapons handlers no longer return fixed readbacks — the
  sequence files' text is the only source. A multi-row speaking sequence should read
  `[[BL-B121]]` first.
  **A bad raw dump/curated file disables every sequence for that aircraft; a bad sequence file
  disables only itself** — neither is fatal (`logger.error` per finding, one stderr banner at
  startup, one spoken line — "System error, bad sequence file, see the logs..." — held until the
  SPU-8 intercom gate opens, see `drain_config_error`). **To add a new effector**: find it in the
  generated `config/sequences/<aircraft-dir>/switch-reference.md` (device/seat/element/shape/
  cmd/args), add a curated entry to that aircraft's `effectors.toml`, then reference it from a
  `*.md` sequence file's row — `switch-reference.md`'s own header has the exact TOML shape to
  copy. **Its Values column** (generator-derived, `render_switch_reference.py`) spells out each
  element's settable range — discrete steps, a continuous range with gain, or `—` for a
  write-only/no-range action — so a sequence author can read off a legal value without guessing
  at ED's own units; `"unknown"` means the generator could not resolve that action's range from
  the source Lua and the row needs a by-hand check before use. For which triggers a sequence file's `run-on-trigger` header cell may name, see
  `config/sequences/triggers.md` (one file, not per-aircraft — triggers are a code enumeration,
  the same for every aircraft), rendered from `belief.effector_sequences.EffectorTrigger`/
  `TRIGGER_INFO` (the single declaration — `effector_engine.py`'s own `EffectorTrigger` is that
  same enum re-exported, not a second copy). `tools/generate_effector_registry.py` (offline, run
  on the Windows DCS machine, Stage 0), `tools/render_switch_reference.py` (regenerates
  `switch-reference.md`; regenerated and staged automatically by the
  `switch-reference-regen.sh` pre-commit hook whenever a commit touches `effectors.toml` or the raw
  dump, so editing sequences/effectors never fails a test), and `tools/render_triggers.py` (regenerates
  `triggers.md` from code alone, staleness-checked by `test_render_triggers.py`, no Windows dump
  needed) are dev tools, not run at body-layer startup. Two tunables, `[belief.effector_engine]`
  in `config/defaults.toml`:
  `EFFECTOR_CONDITION_READBACK_WAIT_S` (how long a run waits, per snapshot, for its one-shot read
  to succeed before giving up and treating every arg as unknown — explicit conditions then skip
  the row, the implicit self-check instead writes if the effector is `absolute_write`)
  and `EFFECTOR_SEQUENCE_STEP_DELAY_S` (gap between rows within one trigger's own run, renamed from
  the old `GUIDANCE_UNIT_SWITCH_DELAY_S`). A **second**, continuously-polled readback class exists
  alongside the one-shot reads above (`GET /watched_args/latest`, Stage 4): `sight_effector.
  REQUIRED_POLLED_ARGS` (886/898/960, each with a code consumer every poll) union
  `config/sequences/<aircraft-dir>/polled.toml` (`effector_registry.load_polled_config`), required
  first then config file order, capped at 64 — a bad entry disables only polling (not sequences),
  an omitted required arg is a startup warning, never an error.
  **`mission-start`/`mission-start-in-air` triggers** (explore-notes, "Two new triggers: mission
  start"): `mission-start` fires once per DCS mission (re)start, on the ground or in the air;
  `mission-start-in-air` fires immediately after it, same poll, only when that same sample is
  airborne. `body.py`'s poll block fires both (never `_check_for_new_mission` itself, which runs
  before that poll's own ownship sample exists) once it trusts the ownship sample is not the
  previous mission's stale cached one — `runner.mission_start_fresh_sample_baseline_t_sim` (the
  `last_t_sim` held immediately before the reset) is compared by `!=`, not `<`, against each
  candidate sample's own `t_sim`, since a restart's new model clock need not be smaller than
  whatever the old one happened to reach. **An air start no longer fires `takeoff`** — only a real
  observed ground→air transition does; `crew_console.on_ground`'s baseline is established from
  that first trusted sample without firing anything. A body-layer process start/restart against an
  already-running mission fires neither — the collector already holds that mission's event at
  the first check, so it is taken as the baseline. **The first mission after body-layer starts
  does fire** when body-layer saw the collector empty first (the usual launch order: body-layer
  up, then the mission started) — `runner.mission_start_absent_seen`, fixed 2026-10-28 after the
  first-event baseline had silently swallowed it. **If no fresh sample arrives before
  `MISSION_START_RESOLVE_FALLBACK_S` elapses** (30 s default, 5–120 s range) — a paused mission
  load, or the rarer `t_sim`-coincidence case — `mission-start` still fires, but the in-air
  classification is dropped rather than guessed from the stale previous-mission sample;
  `TAKEOFF` suppression ends the same poll either way. `mission-start-in-air.md` ships
  (`97bad8fd`); nothing ships for `mission-start` yet.
  **`seat-pilot`/`seat-copilot` triggers** (user, 2026-11-16) fire when the player moves between
  the two seats, read from `apw_seat` (`Export.lua`'s camera-based seat, `belief.ai_pilot_wheel.
  seat_change`): a change between two known seats only, never the mission's starting seat, and
  suppressed (re-baselined) while a mission (re)start resolves, same window as `takeoff`.
  **`attack-run-start`/`attack-run-start-missiles`/`attack-run-stop`** (user, 2026-11-17) fire
  on the edges of `runner.attack_run_state` (`body.attack_run_trigger_edges`): a start only when
  no run was active, the missiles variant instead of the plain one, a stop on every end
  (disengage, drop target, cancel, lost contact) but not a mission restart. Missile launch/impact
  stay BL-B67's own `atgm-*` triggers.
- `src/belief/altimeter_qnh_sync.py` (`[[BL-B118]]`, `plans/bl16-qnh-mission-start/plan.md`) —
  the operator (copilot) altimeter QNH sync: a self-calibrating secant loop on device 42/cmd
  3001/arg 834, armed by `body._maybe_start_altimeter_qnh_sync` at the same two moments
  `_maybe_switch_theatre` adopts a mission's theatre, since QNH is the same kind of mission fact.
  **Deliberately not an effector-sequence trigger** — the registry's row grammar is a fixed menu
  of named `values` per switch (a discrete write with an implicit self-check), with no row type
  for driving a continuous arg to an externally-computed numeric target via an unknown-gain
  relative command, closed-loop; this needs no ownship sample either, unlike `EffectorTrigger.
  MISSION_START`, so tying it to that trigger would only add latency for no benefit. Fails loud
  (`failed_no_response`/`failed_timeout`, one spoken "unable, ..." line via `crew_console.
  drain_altimeter_qnh_failed`) rather than hanging if the knob never responds.
- `src/belief/ai_pilot_wheel.py` (`[[BL-16]]` parked mode, `plans/flight-control/plan.md`) —
  Petrovich flying through ED's AI-pilot wheel. `ParkedFlightState` (single construction site,
  `advance_parked_flight_state`) mirrors `Export.lua`'s AI-wheel status each poll, including the
  camera-derived `player_seat`; AI flying means stick stowed **and** the player in the operator
  seat, so nothing presses from the pilot seat. **Stage P2** adds `AiPilotWheelGoal`: voice
  heading/altitude/speed goals adjusted one parameter at a time with rotation
  (`request_goal`, `decide_ai_pilot_wheel`), plus HVRT translate (`set_hvrt_direction`/
  `clear_hvrt_direction`). What reaches the wire is decided in one place, `goal_param_for_wire`,
  and sent to `POST /command/ai_pilot_goal` only on a `goal_seq` change
  (`body._apply_ai_pilot_wheel_goal`). **Arbitration is latest-command-wins, nothing lost** (a
  main-loop decision, `plans/flight-control/implementation.md` "Review-fix round, 2026-11-16"):
  a translate pauses queued goals, "hold" resumes them, a new goal ends the translate. Unparking
  drops the goal; nothing resumes on the next park -- **except, since BL-16 mode 1 Stage M1
  landed, an unpark with the unpark-take enabled and leased hands him to mode 1 instead of the
  player (Decision 24, U5); only then does Petrovich keep flying.** Known gap: a failed write is
  still marked sent (`[[BL-B122]]`).
- `src/belief/flight_control.py` (`[[BL-16]]` mode 1, Stage M1, `plans/flight-control/plan.md`,
  "Revised 2026-11-18") — Petrovich flying on the raw cyclic/collective/pedal axes.
  `FlightControlState` (single construction site, `advance_flight_control_state`) mirrors
  `Export.lua`'s own per-frame status; `take_controls`/`release_controls` are the two handover
  actions, as pure functions. **BL-16 Stage 3** (`plans/flight-desired-state/plan.md`) deleted
  `decide_flight_control` outright — there is no more `phase` to transition. The numbered
  `flight` channel now carries both handover kinds, and `belief.flight_authority` owns what it
  replaced: `decide_flight_speech` is the mode-change "when" (the urgent "You have controls!"
  line on a forced loss of the stick), and ack-matching against `fd_acks` is the take/release
  confirm/timeout handshake `decide_flight_control` used to run itself. `FlightControlState` is
  now a diagnostics-only mirror; no production code reads its old `phase`/`take_seq`/`held_*`
  fields for their old meaning. **Park and
  unpark change the *mode*, never *who has the controls*** (Decision 24, U5) — a park while
  flying mode 1 silently switches him to the overlay (mode 2), keeping the controls; an unpark
  while flying through the overlay silently switches him back, taken by Lua in the same frame so
  nothing jumps. Only "I have controls" (and the two forced handovers — an unpark mode 1 cannot
  fly, or Lua's own envelope self-release) ever hand the controls back to the player. **The
  invariants this module and its wire keep**: no LAN message ever carries a raw axis value
  (`Export.lua`'s own per-frame capture+wobble derives every `LoSetCommand` write locally; body-
  layer only ever sends bounded goals/limits); neither handover token ever asks "confirm?"
  (Decision 13); the `axes_*` goal actions never write the `ai_pilot_*` one-shots mode 2 owns
  (Co-moving row 11's own leak fix is the cautionary tale for why this one matters).
  `CrewConsole.flight_mode()` is the one place `rules.actions._by_mode` reads to decide which of
  the 16 shared `flight.*` actions' two bodies runs. **BL-16 lift-vector law, Stage LV-1**
  (`plans/flight-lift-vector/plan.md`, U1/U8, "no floor") removed `MIN_IAS_KMH` and every
  commanded-speed floor from this module entirely: `take_controls` no longer takes a `too_slow`
  parameter or returns `"TOO_SLOW"`, `clamp_speed` only ceils now (`[0, MAX_IAS_KMH]`), and
  `flight_control_limits()` no longer sends `min_ias_kmh` on the wire — the real law change (the
  lift-vector control law itself) lives in `Export.lua`'s `flight_control.lua`/`flight_profile.lua`
  on the aircraft-layer side; this module only carried the floor that used to protect it.
  **BL-16 M3** (`plans/flight-lift-vector/plan.md`, "M3 amendment", section A) raises `FLOOR_AGL_M`
  40 → 50 (now THE one effective floor `Export.lua`'s law derives as `F_eff` every step, not only
  a spoken-height clamp) and removes `clamp_altitude`'s own AGL floor entirely — "allow player to
  command any altitude and then accept it"; it now only rejects a negative height. `MAX_CLIMB_VS_
  MPS` is removed from this module and the wire outright (not widened) — "no number limit, limit
  comes from available power" — a power governor inside `Export.lua`'s law replaces it.
- `src/belief/terrain_ahead.py` (`[[BL-16]]` M3, `plans/flight-lift-vector/plan.md`, section B/E)
  — composes the grid of terrain points ahead of the nose (`compose_terrain_grid`, pure, from
  telemetry position/heading) and encodes the newest answered grid for the `flight_lease`'s own
  `terrain` relay field (`build_terrain_relay`). No I/O of its own: `body._compose_and_relay_
  terrain` is the one production caller, composing/sending a fresh grid every poll (never "on
  change" — position and heading change every poll by construction), reading back the aircraft
  layer's latest `GET /line_of_sight/latest` `"terrain"` answer, and joining it against whichever
  `seq` it was sent under via `ConsolePerceptionRunner._terrain_sent` (a small ring of recent
  grids, since the answer lags by at least one poll). Coarsens (doubles the row spacing) rather
  than truncating whenever the configured geometry would exceed the protocol's `MAX_TERRAIN_
  POINTS` (32) — the user's own default numbers (1 + 5×3 = 16) never reach it.

Mission memory — the worth-remembering ledger (BL-8, `plans/bl8-mission-memory/plan.md`):

- `src/mission_memory/entries.py` — `Entry` and its per-kind payloads (`GroupPayload`,
  `AirDefencePayload`, `AttackRunPayload`, `MarkPayload`, `FiredOnPayload`), `EntryPosition`,
  `SeenHow`. Append-only: a frozen dataclass, never mutated once written.
- `src/mission_memory/store.py` — `MissionMemory.append`, the **single construction site** for
  `Entry` — `admission.py`/`marks.py`/`query.py`/`tools.py` contain no `Entry(` call at all,
  grep-enforced (`tests/test_mission_memory_store.py`). Strikes are a separate append (`strikes=
  <seq>`), never an edit; `struck_by` is rebuilt by replaying the log.
- `src/mission_memory/admission.py` — the `group`/`air_defence`/`fired_on` admission rules
  (Decision 3), driven by belief-state transitions once per poll, never by percepts or callouts.
  Holds the four tuning constants (`RESIGHT_MOVE_M`, `RESIGHT_MIN_INTERVAL_S`,
  `FIRED_ON_FOLD_WINDOW_S`, `GROUP_ENTRY_CONFIDENCE_FLOOR`).
- `src/mission_memory/marks.py` — the commanded-mark path (`mark_here`/`mark_target`/
  `mark_offset`/`mark_snail`/`mark_point`), plus `add_mark_elevation`: DCS's ground height arrives
  after the mark is set (`body.queue_mark_elevation` → the flight law's terrain-points send →
  `_apply_mark_elevations`) and is written as a replacement mark, same index, that strikes the
  original (`MissionMemory.append(keep_struck_mark_index=True)`). **A mark is not a contact**: a
  target mark copies the contact's position and carries no `belief_ref`. Deliberately does not
  share `admission.py`'s position-building helper — see that module's own docstring.
- `src/mission_memory/query.py`, `src/mission_memory/tools.py` — the recall/query surface
  (`recall_memory`, `get_contact_history`'s memory-chain fold) and the brain-facing tool wrappers
  (`TOOL_SET` 15 → 17).
- `src/mission_memory/log.py` — JSONL read/write for the store.
- **Import direction (Decision 1), structurally enforced**: `mission_memory/` imports `belief`,
  never the reverse — `tool_api.py` is the one `belief/` file allowed to import `mission_memory`,
  grep-enforced against `src/belief/*.py` by
  `tests/test_mission_memory_import_direction.py`. `crew_console.py`'s need to drive a write
  without importing `mission_memory` is resolved by closure injection in `body.py` (the same
  pattern `speech_log_sink` already uses), not an exception to the rule.

Surfaces and transports:

- `src/belief/crew_console.py` — `CrewConsole`, and `handle_command` is the single dispatcher for **every** player command token (voice, confirm-band answer; the F10 menu was a third, now-removed transport, see `## What this is`).
- `src/belief/utterance.py`, `src/belief/speech.py`, `src/belief/escalation.py` — what he says and when: utterance shaping, event→template routing, escalation to the brain.
- `src/belief/voice_commands.py` — speech-transcript recognition to command tokens.
- `src/belief/brain_client.py`, `src/belief/brain_reply.py` — the brain-layer HTTP seam and structured-reply handling. BR-2 (`plans/brain-tool-calls/plan.md`, merged 2026-11-13) added the addressed tool loop on top: `tool_api.py`'s `BRAIN_TOOLS` (seven read-only query tools, invoked only through `BrainTool.invoke` over a body-bound `ToolContext`) and `BRAIN_COMMANDS` (the allowlisted command tokens, dispatched through the real `handle_command` via a planted `Mention`); `brain_reply.validate_tool_call`/`validate_turn_final` re-validate everything the model returns; `crew_console.BrainTurn` carries one turn's rounds and `drain_brain` runs the loop on the poll thread.
- `src/aircraft_client.py` — HTTP client for the aircraft-layer LAN API. `push_text_line` and the other writes **raise** rather than swallow; the caller's try/except is the designed catch point.
- `src/belief/audio_client.py` — `AudioAdapterClient` (`POST /speak`, `GET /transcripts/poll`). `push_speech`/`stop` still raise `AudioAdapterError` synchronously on the calling thread exactly as before; `[[BL-B106]]` changed *which* thread calls them (`SpeechWorker`'s, not `CrewConsole._print`'s), not this client's own contract.
- `src/belief/speech_worker.py` — `SpeechWorker` (`[[BL-B106]]`, `plans/async-speech/plan.md`): the bounded-FIFO background-thread worker that makes `_print`'s `push_speech` call asynchronous, mirroring `aircraft-layer`'s `AudioPlaybackSender` shape rather than `brain_client.BrainLayerClient`'s single-slot one (speech must preserve order, never silently skip a line). `enqueue`/`interrupt`/`drain_results`, `open`/`close` lifecycle. See the "Voice-latency instrumentation" paragraph above for how it plugs into `CrewConsole`. `[[BL-B133]]` added the PTT hold: `_run` consults `ptt_gate.is_held()` before starting a routine item (never before `_process`'s own already-dequeued, already-playing item), and `interrupt()` also wakes that wait so an urgent arrival drops the held item rather than queuing up behind it.
- `src/belief/ptt_hold.py` — `PttHoldGate` (`[[BL-B133]]`, `body-layer/ROADMAP/BL-B133.md`): `is_held()` reads `aircraft_client.get_ptt_state_latest` (`GET /ptt/state`, already SPU-8-gated server-side) and decides whether the *start* of a new routine utterance should wait — intercom or radio held, debounced only on the release edge (the mechanical two-stage trigger's transit), and a `held=True` reading treated as released once the *telemetry* feed (not the PTT sample's own timestamp — review fix 1, `plans/bl-b133-ptt-speech-hold/review.md`) has gone unrefreshed for `PTT_FEED_STALE_AFTER_S`. `reset_for_new_mission()` is called directly by `body._reset_mission_state` on a genuine DCS mission (re)start, clearing any stuck `held=True` state at that lifecycle event rather than relying on the bound alone.
- `src/body.py` — the poll-loop entrypoint and every `--flag` branch. `main()`'s CLI wiring is untested by design; the runners are tested against fakes.
- `src/detection_trace_writer.py` — the sanctioned ground-truth-plus-belief join. Read-only, one-directional, buffered off the poll loop's critical path.
- `src/ascii_canvas.py` — shared ASCII-canvas primitives (`Canvas`, `wrap`, the ANSI colour constants) extracted from `eyesight_view.py` (`plans/pov-view/plan.md`, `BL-B99`) so `pov_view.py` reuses the same grid instead of forking it.
- `src/eyesight_view.py` — `--eyesight-view`'s top-down plan-view renderer (ownship-relative bearing/range, gaze cone, ground-truth-plus-believed markers). Deliberately shows ground truth — debug/testing/calibration exemption, see its own module docstring.
- `src/pov_view.py` — `--pov-view`'s forward-POV renderer (`plans/pov-view/plan.md`, `BL-B99`), the forward-looking twin of `eyesight_view.py`: a Cartesian azimuth/elevation grid (azimuth from the nose, elevation from the horizon) with the current optic's FOV drawn on it, same ground-truth exemption, ignores anything outside the player bubble.
- `src/run_log_paths.py` — per-run log filenames (`BL-11` Stage 5). The three JSONL logs roll per run rather than appending across sorties, so **the path passed on the command line is not the path written** — see `RUN.md`.
- `src/replay.py` — the BL-0 replay harness; drives any `PerceptionSource` over recorded ownship states.
- `tools/summarize_detection_trace.py`, `tools/speak_samples.py` — post-flight reducer and a dev acceptance aid, not tests.
- `tools/join_voice_latency.py` (`plans/voice-latency-instrumentation/plan.md` Stage 5) — joins `--latency-log`/`--speech-log`/`--belief-truth-log` files by `correlation_id` into one ordered timeline per utterance; the actual "locate the delay" deliverable. Not a test; see its own module docstring for how to read a timeline.
- `tests/fixtures/` — committed synthetic fixtures; see `## Testing` on why they are not gitignored.
