# BL-15 Stage 2 — the mission is read at mission start, "briefing ready"

Context: Petrobrain is a hobby add-on for the DCS World flight-simulation video game. Everything here
concerns the simulated Mi-24P, its AI crewmate Petrovich and simulated missions; nothing here controls
real hardware. Single-player only.

Architect pass, 2026-12-04, on `feature/bl15-stage2-mi-autostart` at `be3bd9b9`. Inputs:
`explore-notes-stage2.md` (decisions 1–13 and the three 2026-12-04 sections — the user's words are
the specification), `alignment-stage2.md` (E1–E11, findings 1–9), `body-layer/ROADMAP/BL-15.md`,
`body-layer/ROADMAP/BL-B143.md`, `plan.md` (Stage 1 as built), and the code named below. New evidence
this pass: `aircraft-layer/research/2026-12-04-mission-file-at-mission-start.md` (DCS flies a temp
copy of every mission).

### Goal

At every DCS mission start, the running mission's `.miz` reaches the Mac, and Petrovich ends up
holding **this mission's** route (always) and **this mission's** reading (cold starts), produced by
the Mission Interpreter or reused from a current stored reading — then says "briefing ready";
nothing from any other mission survives the start.

### Where each decision came from

| decision | source |
|---|---|
| `.miz` Windows → Mac over HTTP; whole chain at once; stop at "briefing ready" | user, 2026-12-04 (Q1–Q3) |
| cold start only, = engines off on the ground at mission start | user, decisions 1 and 8 |
| reuse a stored reading when the mission is unchanged; re-read when edited | user, decision 4 (timestamp) — **the key is U1** |
| restart of the same mission: "briefing ready" again | user, goal-check Q1 |
| hot or air start: no run, no questions, no speech, **route still loaded** | user, Q2 |
| MI failure: "unable briefing" once, early; reason to the log only | user, Q3 |
| lift-off during a run or questions: finish, announce when nothing else is said; questions skipped | user, Q4, Q5 |
| "Petrovich, briefing" → "unable" until the walk-through exists | user, Q6 |
| WP0 = mission start location, then a running number; F10 numbering ignored; data only | user, Q7, Q8 |
| images: build sending support, do not send onward | user, Q10 (**what that means is U5**) |
| missions started from the mission menu; hidden own group not planned for | user, Q11, Q9 |
| questions at a console where MI runs | user, decision 9 (**which console is U3**) |
| content key from the `mission`/`dictionary`/`mapResource` entries | **mine** (U1 asks) |
| cold start read from the mission file's start type | **mine** (U2 asks) |
| MI becomes a small HTTP service on the Mac; body-layer orchestrates; MI never talks to DCS | **mine** |
| body-layer fetches the `.miz` from the collector and hands it to MI; the collector reads the file | **mine** |
| world-model API gains a multi-theatre mode | **mine** |
| route read first on every start, without the model and without the world model | **mine** |
| a mission switch cancels the old run at its next stage boundary | **mine** |
| body-layer started mid-mission: route and stored reading loaded silently, never a model run | **mine** |
| wording of the four lines | **mine** (below; change freely) |

### Effort against value — said before the plan

The chain touches **five subprojects** (aircraft-layer Hook and collector, a new service mode in
mission-interpreter, world-model's API, body-layer, plus a run script and the launcher table). What
the pilot gets **in the cockpit** from this stage alone is narrow: the spoken status ("briefing
ready" / "mission questions, commander" / "unable briefing") and the mission questions. The route is
data with no consumer until BL-B143/BL-17/BL-B89, and the reading has no consumer until the
walk-through (its own explore) or BL-W19. That is the user's chosen order, and the plan follows it.

The stages are ordered so the cheaper half pays first: Stages 1, 4 and 5 deliver **the route per
mission, cleared at every start**, with no model, no console, no world model — closing finding 1 for
good and giving BL-B143 its data. Stages 2, 3 and 6 (the model run, the console, multi-theatre) are
where the cost is. If the walk-through explore is far off, stopping after Stage 5 is a legitimate cut
point; the plan does not depend on it.

### Investigator dependency — not dispatched; Stage 0 is a probe flight

The unknowns are DCS runtime behaviour on the user's build: what `DCS.getMissionFilename()` returns
for a mission-menu start, whether the temp copy's mission table is byte-identical to the original,
whether the temp copy is still there seconds later. None can be answered from installed files on this
machine (`DCS_INSTALL_PATH` unset — not the DCS box). Existing logs already answer the biggest part —
DCS loads every mission from `%TEMP%\DCS\tempMission.miz`, and a third-party Hook logs the original
path four times in five (research note above) — so an investigator pass would add a web read of
OpenKneeboard's source and nothing that changes the design. **Stage 0 is a short probe flight**; the
Mac-side stages (1–3) do not depend on it and run meanwhile.

### Affected Modules / Files

**aircraft-layer**
- `dcs-export/petrobrain-mission-start-hook.lua` — two more best-effort fields in the existing
  datagram, read exactly like `qnh` (`pcall`, `nil` on any failure): `mission_path`
  (`DCS.getMissionFilename()`) and `temp_mission_path` (the loaded temp copy, path per Stage 0).
- `src/schema/mission_start.py` — `MissionStartEvent` gains `mission_path`, `temp_mission_path`
  (from the Hook), and collector-computed `mission_key: str | None`, `mission_size_bytes: int | None`,
  `mission_file_error: str | None`.
- `src/collector/mission_start_receiver.py` (or a new `collector/mission_file.py` it calls) — on each
  event, pick the file (preference set by Stage 0), validate it (`.miz` suffix, regular file, size ≤
  cap, a zip with a `mission` entry), compute the key (U1), never raise.
- `src/api/server.py` — `GET /mission_start/miz?key=<key>`: the bytes of the current event's file,
  `application/zip`, `409` if the key no longer matches (file changed or a newer event), `404` if
  none. Read-only.
- `WORKFLOW.md`, `CLAUDE.md` — Hook redeploy note; channel inventory line.

**mission-interpreter**
- `src/player_intent/main.py` → the pipeline body moves into one function both the CLI and the
  service call (`interpret(...)`); **no second pipeline.**
- `src/runtime/route_read.py` (new) — model-free route read: parse → `filter_crew_available` →
  ownship via **the existing resolver in `schema/build.py`** (`_find_ownship`, today typed over the
  enriched tree: lift it to work on the crew-available groups and have `build.py` call the same
  function — not a second resolver) → compact route points with `place_name=None`, plus the start
  kind (U2). No world model, no Ollama.
- `src/miz/mission_key.py` (new) — the U1 key. The collector computes the same key on Windows; module
  independence means each subproject carries its own few lines, so both test against **one committed
  expected hex value for the synthetic fixture**, copied into each test, so a drift fails both.
- `src/player_intent/console.py` — a stop signal: a question not answered when stopped yields **no
  answer**, never an empty `FACT` (today EOF records `""` as a `player:console` FACT — that must not
  happen on a skip).
- `src/service/` (new) — `server.py` (stdlib `ThreadingHTTPServer`, the brain-layer server's shape),
  `runs.py` (one worker thread, FIFO, one run per key), `store.py` (readings on disk).
- `RUN.md`, `CLAUDE.md` — service mode.

**world-model**
- `src/api/__main__.py`, `src/api/server.py` — a `--world-model-dir` mode beside `--db/--theatre`:
  the request's `theatre` (already required on every route) picks `<dir>/<theatre.lower()>-full.sqlite`,
  opened lazily, after **the same two guards body-layer runs** (`theatre in THEATRE_PROJECTIONS`, the
  built-region mismatch check) and through the same read-only open path.

**body-layer**
- `src/mission_reading_client.py` (new) — `MissionInterpreterClient`, a background-thread HTTP
  client in `belief/brain_client.BrainLayerClient`'s shape: fetches the `.miz` from the collector,
  talks to the MI service, deposits results; the poll thread never does a transfer.
- `src/belief/briefing.py` (new) — `BriefingState` (frozen) and `advance_briefing_state`, the
  **single construction site** besides the default; the "when" of this behaviour lives here and
  nowhere else (root `CLAUDE.md`, behaviour as actions and params).
- `src/belief/mission_phase.py` — a `load_mission_understanding_data(obj)` entry beside the path
  loader (same parser); `math.isfinite` on every route coordinate.
- `src/body.py` — runner fields `briefing_state`, `mission_reading`; wiring after
  `_check_for_new_mission`; the three spoken lines' drains; `--mission-understanding` per U4;
  `--mission-interpreter-url`.
- `src/belief/crew_console.py` — three one-shot pending lines, drained like `drain_config_error`.
- `config/rules/briefing.lua` (new) — "briefing" / "ready for briefing" / "do briefing" →
  `unable(...)`, category `always`.
- `src/aircraft_client.py` — `get_mission_file(key)` (bytes, streamed, size-capped).
- `RUN.md`, `CLAUDE.md`, `tests/` (Stages 5–6).

**run-scripts / launcher**
- `run-scripts/run-mission-interpreter.sh`, `run-scripts/run-world-model-api.sh` (new; forward `"$@"`).
- `launcher/src/launcher/services.py` — world-model API in the Mac table; MI per U3.

### Design Overview (diagrams)

**1. Mission start to "briefing ready"**

```mermaid
flowchart TD
  S["DCS mission start<br/>(onSimulationStart)"] --> R["body-layer: clean slate<br/>(Stage 1 reset now also clears<br/>reading, route, briefing state, pending lines)"]
  R --> K{"collector gave a<br/>mission key?"}
  K -- "no (file unreadable)" --> KF["log reason<br/>on the ground: 'Unable briefing.'"]
  K -- yes --> L{"MI has a stored reading<br/>for this key?"}
  L -- "full reading" --> LF["load route + reading"]
  LF --> LC{"cold start?"}
  LC -- yes --> BR["'Briefing ready.'"]
  LC -- "no" --> Q0["silent"]
  L -- "none / route only" --> F["fetch .miz from collector<br/>hand it to MI"]
  F --> RR["MI route read: seconds,<br/>no model, no world model<br/>→ route + start kind"]
  RR --> LR["load route"]
  LR --> C{"cold start?<br/>(U2)"}
  C -- "no: hot / air" --> Q1["silent; done"]
  C -- yes --> M["MI full run<br/>(world model + Ollama), ~1–3 min"]
  M -- "has questions" --> MQ["'Mission questions, commander.'<br/>answers at MI's console"]
  MQ --> M2["run continues"]
  M2 --> D
  M -- done --> D["load reading"]
  D --> BR
  M -- fails --> U["'Unable briefing.'<br/>reason → log"]
  LO["lift-off"] -. "questions still open:<br/>finish without answers" .-> M2
  NS["another mission starts"] -. "old run cancelled,<br/>its result never loaded" .-> M
```

**2. Who owns what**

```mermaid
flowchart LR
  subgraph WIN["Windows box"]
    DCS["DCS<br/>(authoritative: the mission file,<br/>which file is loaded)"]
    HOOK["mission-start Hook<br/>owns: sequence, path(s)"]
    COL["collector<br/>owns: latest event, mission key,<br/>the file's bytes on request"]
    DCS --> HOOK -- "UDP 7799 (loopback)" --> COL
  end
  subgraph MAC["Mac"]
    BODY["body-layer<br/>owns: WHEN (briefing state),<br/>the loaded reading + route for THIS mission,<br/>what is spoken"]
    MI["MI service<br/>owns: readings store (by key),<br/>runs, questions console"]
    WM["world-model API<br/>(multi-theatre)"]
    OL["Ollama"]
    CON["MI terminal<br/>(questions)"]
  end
  COL -- "HTTP: event + key<br/>GET /mission_start/miz" --> BODY
  BODY -- "HTTP: lookup / PUT .miz /<br/>full / finish / cancel" --> MI
  MI --> WM
  MI --> OL
  MI <--> CON
```

body-layer is the only caller of MI and the only thing that speaks; MI never talks to DCS or the
collector; the collector never interprets a mission (it hashes three zip entries, nothing more).

**3. One cold start of a new mission**

```mermaid
sequenceDiagram
  participant H as Hook
  participant C as collector
  participant P as body-layer poll thread
  participant W as body-layer MI client thread
  participant M as MI service
  participant T as MI terminal
  H->>C: {seq, theatre, qnh, mission_path, temp_mission_path}
  C->>C: pick file, validate, key = hash(mission tables)
  P->>C: GET /mission_start/latest
  P->>P: reset (Stage 1) + briefing state = Started(key)
  P->>W: lookup(key)
  W->>M: GET /readings/{key}
  M-->>W: none
  W->>C: GET /mission_start/miz?key
  W->>M: PUT /missions/{key} (.miz bytes)
  M-->>W: route + start kind (cold)
  W-->>P: RouteResult(key)
  P->>P: key current? load route; cold → request full
  P->>W: full(key)
  W->>M: POST /readings/{key}/full
  M->>T: questions
  W->>M: GET /readings/{key} (every 2 s)
  M-->>W: awaiting_answers
  W-->>P: Status(key, awaiting_answers)
  P->>P: "Mission questions, commander."
  T->>M: answers
  M-->>W: done + reading
  W-->>P: ReadingResult(key)
  P->>P: key current, theatre = DCS theatre? load; "Briefing ready." when channel clear
```

**4. States**

```mermaid
stateDiagram-v2
  direction LR
  state "body-layer BriefingState.phase" as B {
    [*] --> IDLE
    IDLE --> LOOKUP: mission start, key known
    IDLE --> FAILED: mission start, no key
    LOOKUP --> ROUTE_ONLY: route loaded, not cold
    LOOKUP --> RUNNING: route loaded, cold, no full reading
    LOOKUP --> READY: full reading found
    RUNNING --> READY: done (current key)
    RUNNING --> FAILED: MI failed / unreachable > give-up
    LOOKUP --> FAILED: MI unreachable / bad file
  }
  state "MI run (per key)" as R {
    [*] --> ROUTE_READY: PUT .miz
    ROUTE_READY --> QUEUED: full requested
    QUEUED --> RUNNING_M: worker free
    RUNNING_M --> AWAITING_ANSWERS: questions exist
    AWAITING_ANSWERS --> DONE: answered / finish-without-answers
    RUNNING_M --> DONE: no questions
    RUNNING_M --> FAILED_M: error
    QUEUED --> CANCELLED: cancel
    RUNNING_M --> CANCELLED: cancel (next stage boundary)
    AWAITING_ANSWERS --> CANCELLED: cancel
  }
```

Every mission start returns body-layer's state to `IDLE` (Stage 1's `__init__` reset, which already
drops `mission_phase_tracker` today). A restart of the same file re-enters `LOOKUP` with the same
key and **attaches to the run in flight** — MI holds one run per key, so no second run and no second
set of questions.

### The reuse key (U1)

The user's rule (decision 4) is *"edited since it was read → read again"*. The obvious timestamp
breaks it here: DCS loads a **temp copy** at every start (research note, finding 1), and the API that
names the original returned the temp copy in one of five logged loads (finding 2). The copy's
modification time changes every start → every restart re-reads (breaks E3).

**Recommended key: SHA-256 over the uncompressed `mission`, `l10n/DEFAULT/dictionary` and
`l10n/DEFAULT/mapResource` entries**, computed by the collector on Windows (~0.4 MB read from a
16 MB sample, measured on `Mission 02-Bagram.miz`). Unchanged mission → same key wherever the file
lives; any ME save that changes the mission → new key; clocks never compared. It misses only a swap of
an image file under the same name — images are not used yet. The key travels in
`/mission_start/latest`, so a reuse costs **no transfer**.

Stage 0 confirms the temp copy's mission table matches the original. If it does not, the collector
must read the original path, and the key is unchanged in kind. The user's timestamp rule is the
fallback (U1 option B): equality of the original file's Windows `mtime` and size — one clock,
valid only if the probe shows `getMissionFilename()` reliably names the original.

### Cold start (U2)

Decision 8: *engines off on the ground at mission start*. Nothing in telemetry carries engine state
today (no `LoGetEngineInfo` or RPM arg anywhere in `Export.lua`). The mission file states it: the
player group's first route point `type` — `TakeOffParking` / `TakeOffGround` spawn cold;
`TakeOffParkingHot` / `TakeOffGroundHot` / `TakeOff` (runway) spawn hot; anything else (e.g.
`Turning Point`) is an air start. `TakeOffParking`/`TakeOffGround` are real-bytes-confirmed in
`mission-interpreter/research/2026-09-12-miz-validation-against-real-sample.md`; the `*Hot` spellings
are pydcs knowledge, confirmed by Stage 0's hot-start mission. An unknown type is **not cold**
(route only, logged). This is the same fact DCS spawns from, known before anything runs, with no new
export channel or Mi-24P arg hunt.

### Waypoints (BL-B143's data)

The route is the ownship group's `route.points` in file order. MI already numbers them from 0
(`runtime/compile._build_route`, `enumerate`), and DCS's first route point *is* the group's start
position — so **index 0 = mission start location, then a running number**, with no remapping. F10
numbering is never consulted. WP0's position is the route point's own `x`/`y` — for a parking start
that is the take-off point as the file states it, which may sit some hundreds of metres from the
parking spot. Stage 0 logs both distances; if the user wants the spawn spot instead, it is a one-line
change in `route_read`. Nothing here reads "waypoint N" — that is BL-B143's.

### What "the reading" is in body-layer

`runner.mission_reading: MissionReading | None` — key, source path, theatre (provenance), the parsed
route and phases, and the compact artifact as received (opaque, kept for the walk-through). The
`MissionPhaseTracker` is rebuilt from it. Both are per-mission runner fields, so the existing Stage 1
reset clears them with no new reset code; the generic reset test's preserve-set gains nothing
(`.claude/agent-memory/implementer/feedback_generic_reset_preserve_set.md`). A result is loaded only
if its key equals `runner.briefing_state.key` **and** its theatre equals the DCS-reported
`runner.theatre` (DCS authoritative); anything else is dropped with a log line.

### Lines (mine — change freely)

- `"Briefing ready."` — cold start, reading loaded.
- `"Mission questions, commander."` — MI is waiting at its console.
- `"Unable briefing."` — failure on a cold start, or no file on the ground; reason to the log.
- `"Unable, no briefing yet."` — the `briefing` rule, true whether or not a reading exists.

All three proactive lines: once per mission, drained like `drain_config_error` (held, never dropped,
while the SPU-8 intercom is closed, `silenced` is on, or body-layer is in refusal mode), **plus** a
channel-clear gate (`CalloutScheduler` not modelled busy, the `_speak_or_defer` test) — "when nothing
else is being said". Not gated like contact callouts and not by the on-ground scan silence (BL-B82):
these are status notices, not scanning.

### Implementation Plan

**Stage 0 — probe flight (user, Windows; can start now).** A throwaway Hook
(`dcs-export/petrobrain-mission-file-probe-hook.lua`, deleted after) logging at `onMissionLoadBegin`
and `onSimulationStart`: `DCS.getMissionFilename()`, `DCS.getMissionName()`, `lfs.tempdir()`,
`lfs.attributes()` of both paths. Fly: a mission-menu start of a cold-start mission; an in-sim
restart; a hot-start (ramp, engines running) mission; an air-start mission; one campaign mission.
Then copy the original `.miz` and `tempMission.miz` of one start into `win-mac-sync/from-windows/`.
On the Mac: compare the three entries' hashes; check images survive in the temp copy; read each
mission's player start type. Result appended to the 2026-12-04 research note. **Gates Stage 4's file
preference and U1's final form; nothing else.** Test card via `/test-card`, branch `main` not needed
(probe Hook only).

**Stage 1 — MI: route read, start kind, readings store (library, no HTTP).** `route_read.py`
(model-free; place names `None`), the start-kind table (U2), `service/store.py`: one directory per
key under a `--readings-dir` **outside the repo** (run script default `~/dcs-petrobrain-mission-
readings/`, beside the world-models directory — third-party missions never near version control),
holding the received `.miz`, `route.json`, `reading.json` (compact) + `understanding.json` (full),
and `meta.json` (key, source path, size, received wall time, MI `SCHEMA_VERSION`, model, whether
questions were answered or skipped). Atomic writes (temp + rename). A stored reading with another
`SCHEMA_VERSION` is not current. Key format validated (64 hex chars) before it ever names a directory.
Tests on the synthetic fixture: WP0 = first point and running numbers; each start type → kind;
unknown → not cold; a hidden/late-activation group never contributes a route point (MI-1.5 filter
still in the path); store round-trip; bad key rejected.

**Stage 2 — MI service.** `service/server.py`, port **7802** (7790–7801 are taken; 7809 once —
implementer re-greps), mirroring brain-layer's server and job shape:
`GET /readings/{key}` → `{state, start_kind, route, reading, reason}`;
`PUT /missions/{key}` (zip body, size cap 100 MB — a first cut, 6× the one measured sample; checks
the key against the bytes' own hash) → runs the route read synchronously, stores, returns it;
`POST /readings/{key}/full` (idempotent: an existing run or reading for the key is returned, never a
second run); `POST /readings/{key}/finish-without-answers`; `POST /readings/{key}/cancel`;
`GET /health`. One worker thread, FIFO. The full run is the CLI's `interpret(...)`, with the theatre
taken from the `.miz` and passed to the world-model API (validated there). The console prints a
header naming the mission file before its first question, reads stdin on its own reader thread, and
stops on finish/cancel: unanswered questions produce no answer (the model's guess stands, untagged
by the player). Cancel is honoured at the next stage boundary (the in-flight model call completes and
is thrown away); a cancelled run stores nothing. Failure reasons are a closed set
(`ollama_unavailable`, `model_not_pulled`, `world_model_unavailable`, `bad_mission_file`,
`internal_error`) plus the exception text in the MI log. Startup re-reads the store; runs in flight
at a service restart are lost (body-layer sees "none" and re-requests on its next lookup). Tests
against the existing fake Ollama/world-model doubles: dedupe, cancel, skip (no FACT), each failure
reason, size cap, key/bytes mismatch, CLI unchanged.

**Stage 3 — world-model API multi-theatre mode; run scripts.** `--world-model-dir` mode as above
(lazy per-theatre connections on the single serving thread; unknown or unbuilt theatre → `400` with
a reason, which MI maps to `world_model_unavailable`). `run-world-model-api.sh` (launcher Mac table),
`run-mission-interpreter.sh` (per U3). Tests: two small fixture regions, swap per request, unknown
theatre, path-shaped theatre string rejected before any path is built (security memory
`project_mission_theatre_field_unsanitized_into_path_and_sqlite_uri`).

**Stage 4 — aircraft-layer: path in, key and bytes out (after Stage 0).** Hook fields, schema,
collector file pick/validate/key, `GET /mission_start/miz`. The collector opens only a path named by
the latest event, only a regular `*.miz` file under the cap, read-only; a forged loopback datagram
can at most make it serve another `.miz` on the box (the Stage 1 forged-datagram risk class, accepted
2026-10-19 — Security re-confirms). Tests: real server, fixture `.miz`; key stable across a re-zip of
identical entries and changed by an edit; oversized, non-zip, missing entry, non-`.miz`, directory →
`mission_file_error`, key `null`; `409` after the file changes; old Hook (no path fields) still parses;
`luac5.1 -p` and the `GETGLOBAL` check on the Hook.

**Stage 5 — body-layer: the route path.** `MissionInterpreterClient`, `belief/briefing.py`,
runner fields, wiring: after `_check_for_new_mission` (both a genuine start and the adopted first
event), `advance_briefing_state` and the client calls. Route loaded on every start with a key; no
model run yet (cold behaves like hot this stage). An adopted first event (body-layer started
mid-mission) loads route and any stored reading silently and **never** requests a run. `--mission-
understanding` per U4. Results with a non-current key or a theatre ≠ DCS's are dropped. Tests: every
row of the Co-moving Fields tables below that this stage reaches; the reset clears reading, tracker
and briefing state (generic test); stale-key result discarded; restart of the same key loads again
without a new `PUT`; MI unreachable on a hot start → log only; non-finite route coordinate → whole
reading rejected; no transfer on the poll thread (the client is the only caller of the `.miz` fetch).

**Stage 6 — body-layer: the full run and the four lines.** Cold → `full`; status mirroring; the three
pending lines and their drains; lift-off (the existing observed ground→air `takeoff` edge, never an
air start) → `finish-without-answers` if the run is still open; mission switch → `cancel` of the old
key; MI unreachable for longer than `MI_UNREACHABLE_GIVE_UP_S` while a cold-start run is pending →
"Unable briefing."; `config/rules/briefing.lua`. Tests: one per Co-moving row; each line at most once
per mission; held while intercom closed / silenced / refused / channel busy, then spoken; never
"briefing ready" for a key that is not current; same-key restart says "briefing ready" again and asks
no second set of questions; `tools/check_rules.py` clean.

**Stage 7 — performance + security (one batch over Stages 1–6, per root `CLAUDE.md`), docs, card.**
`RUN.md`s, `CLAUDE.md`s, `WORKFLOW.md`, `/command-map` for the new phrasings. Live card (branch named
in the card): cold start of a never-read mission → questions line, answers, "briefing ready"; in-sim
restart → no run, no questions, "briefing ready" within seconds; edit and save the mission → re-read;
hot start → silent, route logged; MI service stopped → "unable briefing"; lift-off with questions
open → reading finishes, line arrives in flight when quiet; "Petrovich, briefing" → "Unable, no
briefing yet."

Batches: Stages 1–3 back to back (Mac only, while Stage 0 waits); Stage 4 after the probe;
Stages 5–6 together. Performance and Security once, after Stage 6, unless the user wants the route
path merged first.

### Co-moving Fields

Step 6a fires: body-layer's briefing phase is co-moved by DCS (mission key), the MI service (run
status), telemetry (lift-off) and internal advance. `BriefingState` does not exist yet, so the
construction-site grep cannot be run; instead **the plan fixes the construction sites**:
`BriefingState()` only as the runner field's default (the reset), and every other value only from
`advance_briefing_state` via `dataclasses.replace`. A grep test enforces it (the `ParkedFlightState`
precedent). The implementer greps `MissionReading(`, `MissionPhaseTracker(` and `BriefingState(`
after Stage 6 and adds any site found to this table.

| Field | Written by | Transition | Must hold true after |
|---|---|---|---|
| `briefing_state` (all fields) | internal (reset) | any mission start | `phase is IDLE`, `key is None`; `mission_reading is None`; `mission_phase_tracker is None`; all three pending lines `False` |
| `briefing_state.key` | external (collector event) | mission start, key known | equals the event's `mission_key`; `phase is LOOKUP` |
| `briefing_state.key` | external | mission start, key `null` | `phase is FAILED`; "unable" pending only if the mission-start classification says on the ground |
| `mission_reading`, `mission_phase_tracker` | internal (result applied) | route result, key current | route loaded; tracker built from it; `phase` ROUTE_ONLY (not cold) or RUNNING (cold, no full) |
| same | internal | result, key **not** current | unchanged; nothing pending; one log line |
| same | internal | result, theatre ≠ DCS theatre | unchanged; `phase is FAILED`; "unable" pending only if cold |
| `briefing_state.mi_status` | external (MI) | `awaiting_answers` seen | questions line pending iff not already said this mission |
| `mission_reading` | internal | `done`, key current | full reading replaces route-only reading (same key); `phase is READY`; "briefing ready" pending iff cold |
| `briefing_state.phase` | external (MI) | `failed` / unreachable past give-up | `phase is FAILED`; "unable" pending iff cold; reading stays whatever route was loaded |
| `briefing_state.finish_sent` | external (telemetry lift-off) | ground→air edge while RUNNING | `finish-without-answers` sent once for this key; `phase` still RUNNING |
| old key's run | internal | mission start with a **different** key while RUNNING | `cancel(old key)` sent; old results dropped by the key check |
| old key's run | internal | mission start with the **same** key while RUNNING | no cancel, no new run; questions line may be said again (clean slate, Q1's logic) |
| pending lines | internal (drain) | spoken | flag cleared; never re-armed until the next mission start |

MI service, per key: `state`, `skip_answers`, `cancel_requested`, the stored files. `PUT` on a key
with a stored route returns it without re-parsing; `full` on a key with a run or a stored full reading
returns that; `cancel` after `DONE` is a no-op (the reading stays stored — it is a correct reading of
that file); `finish-without-answers` before questions start makes them skipped when reached.

### Constants checked

Grep of `body-layer/src` and `body-layer/config/defaults.toml` for timeouts on the same concept: none
governs this. Nearest are `MISSION_START_RESOLVE_FALLBACK_S` (30 s, waiting for a fresh ownship
sample after a start) and `BRAIN_REPLY_MAX_AGE_S` (20 s, brain reply age) — different concepts.

- `MI_UNREACHABLE_GIVE_UP_S` — new, `body-layer`, **tunable** (`tuning.py`, it decides when he says
  "unable"): 30 s first cut, `lo=5`, `hi=300`. Source: stated first cut — longer than a service
  restart, shorter than a cold start's taxi.
- Client status-poll cadence 2 s — a literal: it only bounds how late a notice can be on a
  minutes-long process; not a behaviour decision.
- `.miz` size cap 100 MB — collector and MI each declare their own literal (outside body-layer, no
  tuning loader; module independence). Source: 6× the one measured 16 MB sample.
- No overall run timeout: questions may wait until lift-off by user decision; model calls are bounded
  by MI's own Ollama client timeouts.

### Boundary values

- Collector: `os.stat` size/mtime → finite by construction; still `math.isfinite`-checked before the
  JSON, a failure is `mission_file_error`.
- body-layer parsing the event: `mission_key` must match `^[0-9a-f]{64}$` or is treated as missing.
- body-layer parsing MI's route/reading JSON: **`json.loads` accepts `NaN`/`Infinity`**, so every
  `x`/`y` is `math.isfinite`-checked; one bad value rejects the whole reading as malformed — same path
  as a missing field, never a default position.
- MI parsing route points from the `.miz`: a non-finite `x`/`y` makes that mission's route empty and
  the route read fails `bad_mission_file` (never a plausible-looking point).

### Invariants

- **DCS authoritative / code owns facts**: route positions and start kind are read from the DCS
  mission file, deterministically; the reading's theatre must equal DCS's reported theatre to load.
- **No omniscience / author-only filter**: the full run enters MI by `interpret(...)`, the same front
  door the CLI uses, so `filter_crew_available` and `threat_signals` apply unchanged; the route read
  runs through `filter_crew_available` too. Nothing image-related leaves MI (U5); when images are used
  later, only the player side's briefing picture and `KNEEBOARD/IMAGES/` are crew knowledge — the
  other side's pictures and trigger-revealed files are author-only (goal check, finding 5).
- **Read-only DCS access**: the collector reads Saved Games / Temp; nothing is written on Windows.
- **Third-party missions out of git**: readings dir is outside the repo.
- **Module independence**: every new seam is HTTP/JSON or bytes over HTTP; MI imports nothing from
  body-layer or world-model; body-layer imports nothing from MI (it keeps hand-parsing the compact JSON).
- **Model work on the ground** (E10): runs start only at a mission start; an adopted mid-mission event
  never starts one; a run still going at lift-off finishes by user decision (Q4).
- **Sane values**: four fixed lines; no position is ever defaulted.

### Risks & Unknowns

- **Stage 0's answers** (U1's final form, file preference) — probe, not assumption.
- **Ollama with two models.** The brain's `qwen3:4b` and MI's `inkling-2-mini` share one Ollama on the
  ground; whether both stay resident or swap is unmeasured, as is `inkling-2-mini`'s MI run time
  (qwen 1:12–3:19 min:s). If they swap, brain answers on the ground slow during a run. Measure on the
  first live run; not designed around.
- **A run that finishes in flight** loads the model in flight (Q4 accepted); same swap question.
- **The console in VR** means headset off mid-startup — accepted as temporary (decisions 3 and 9).
- **Body-layer started mid-mission** gets no automatic reading if none is stored — deliberate (E10).
- **The temp copy may vanish** before the collector reads it (Stage 0 checks); the original path is
  then required.
- **`onMissionLoadBegin` would give a ~10–60 s head start** (research note, finding 3) — not used:
  it adds a "load started, sim not yet" state and an aborted-load case. A cheap later improvement.
- **Kneeboard pages outside the `.miz`** (the user's own `Saved Games\DCS\Kneeboard\` folder) are not
  carried — only the mission's own pages are.

### Second-order effect

Unblocks BL-B143 (the route per mission exists), the walk-through explore (a reading exists for every
cold start), and BL-W19 (a per-mission phase tracker exists again after every start, not only from a
startup flag). It also gives MI a service shape the later spoken-questions phase (decision 3,
deferred) can reuse.

### After merge (step 10, owed then)

- `body-layer/ROADMAP/BL-B143.md` says "body-layer loads the compact route at start-up" — amend to the
  per-mission route.
- `body-layer/CLAUDE.md` / `RUN.md` / `mission-interpreter/RUN.md` describe `--mission-understanding`
  and the CLI as the only path — update in Stage 7.
- Scan open plans for `--mission-understanding` assumptions (`grep -rl mission-understanding plans/`
  found only finished plans this pass).

### Decisions Requiring User Input

**Answered 2026-12-04 (user, verbatim):** *"for BL-15 Stage 2, recommendations accepted, diagrams ok. ok to
proceed."* So: U1 A (a hash of the mission's own tables, computed on Windows); U2 the mission file's start type;
U3 the MI service in its own Mac terminal tab, started by hand; U4 remove `--mission-understanding`; U5 the
whole `.miz` travels intact and is kept beside its reading, nothing extracts or sends images yet. The Design
Overview diagrams are approved as they stand.

- **U1: Reuse key.** A) a hash of the mission's own tables (`mission`, briefing text, image map),
  computed on Windows; B) your timestamp rule, on the original file's Windows timestamp and size. —
  **recommend A**; why: DCS flies a temp copy whose timestamp changes every start, A works whichever
  file DCS names and still re-reads after any real edit, at the same cost.
- **U2: How "cold start" is told.** From the mission file's start type for your aircraft (parking/
  ground cold = cold; hot ramp, runway, air = not) rather than from engine readings. — **recommend
  the file**; why: it is exactly what DCS spawns from, known before anything runs; engine readings
  need a new export channel and a probe for the Mi-24P's gauge args.
- **U3: Where the questions console lives.** The MI service runs in its own Mac terminal tab started
  by hand (questions typed there), not under the launcher, whose services cannot be typed into. —
  **recommend the terminal tab**, for now; why: decision 9 called the console temporary; a launcher-
  friendly question client is extra build for a stopgap.
- **U4: `--mission-understanding`.** Remove the flag (readings arrive per mission now), or keep it as
  a manual reading for whatever mission is running when body-layer starts. — **recommend remove**;
  why: it already lasts only until the first mission start, and a hand-picked file is the one way a
  wrong mission's route could still get in.
- **U5: What "support for sending images" means.** Proposed: the whole `.miz` travels intact and is
  kept beside its reading on the Mac (briefing pictures and kneeboard pages included); nothing
  extracts, lists or sends images onward yet. — **recommend this**; why: the consumer and its needs
  are undefined until the briefing-images task; anything more is a guess at its interface.
