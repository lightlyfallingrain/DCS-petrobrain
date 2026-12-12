# BL-B123 — Pilot and copilot seats: plan

Video game add-on context: Petrobrain is a hobby add-on for the DCS World flight-simulation video
game; the seats, the 9K113 and attack runs named below are simulated Mi-24P cockpit systems, not
real hardware.

**No goal check on file.** The user skipped `goal-aligner` for this dispatch; there is no
`plans/bl-b123-seats/alignment.md`. This plan is built from `body-layer/ROADMAP/BL-B123.md` and
`plans/bl-b123-seats/explore-notes.md` (today's `/explore` conversation) alone — the user's own
verbatim answers stand in for the goal check's "player expectations" step.

### Goal

The player picks the pilot (rear) or copilot/operator (front) seat; Petrovich takes the other one,
and his naked-eye visibility, his sight (9K113) access, and his effector sequences all follow from
*which* seat he is in and whether he currently has the flight controls — scoped, per the explore
session, to flying and looking around only; pilot-seat switch procedures are deferred to Lua rules
the user will write later.

### What already exists (confirmed by reading code, not re-stated from the entry files)

- `belief.ai_pilot_wheel.ParkedFlightState.player_seat: Literal["pilot","operator"] | None`,
  read from `Export.lua`'s camera-based `apw_seat`. `"pilot"` = player in the rear seat (today's
  default — Petrovich is copilot); `"operator"` = player in the front seat (Petrovich is pilot).
  `seat_change()` already fires `seat-pilot`/`seat-copilot` effector triggers on a change between
  two *known* seats.
- `belief.crew_state.CrewState.seat: Literal["pilot","copilot"]` exists as a **named stub**, always
  `"copilot"`, un-read by anything (`rules.gates` never checks it — grepped, zero consumers). Same
  for `eyes_free` (always `True`) — out of scope here, belongs to `[[BL-B116]]`.
  `current_crew_state()` (`crew_console.py` ~L3588) is the one construction site.
- `perception.cockpit_mask.COCKPIT_MASKS: dict[str, OcclusionMask]`, keyed by station (D6), with
  only `STATION_CO_PILOT` populated — the front seat's measured mask. `check_visibility()`
  (`visibility.py` L1014) and two call sites in `body.py` (expected-area-look evidence ~L2133,
  `--eyesight-view`'s rear-cutoff readout ~L3232) all **hardcode** `COCKPIT_MASKS[STATION_CO_PILOT]`
  — there is no station parameter anywhere in this chain today.
- `ConsolePerceptionRunner.run_once(*, flying: bool = False)` (`body.py` ~L1125) already clamps the
  chosen optic to `UNAIDED_OPTIC` whenever `flying` is true (U6, built) — "the same external-clamp
  shape ... not an `OpticState` field." This is the exact mechanism the sight-reachability half of
  this plan reuses.
- `belief.effector_engine.PETROVICH_ROLE: Final[str] = "copilot"` is a **module constant**, not
  derived from anything — `_sequence_for()` always looks up `(AIRCRAFT, "copilot", trigger)`
  regardless of actual seat. `seat-pilot.md` (fires when the player moves *into* the pilot seat,
  i.e. Petrovich becomes copilot) happens to carry `petrovich-role: copilot`, so it works today by
  coincidence; there is no `seat-copilot.md` yet.
- Sight-family voice commands are plain Python handlers in `CrewConsole.handle_command`'s token
  dispatch, **not** Lua rules routed through `rules.gates.GATE_REGISTRY` — that registry's own
  docstring already anticipates "`copilot_sight`/9K113 ... declared when those rule groups are
  ported," which they are not. The closed set of 9K113-touching handlers, found by grepping every
  `self.sight_ready` read plus `_handle_launch`:
  - `_handle_observ_on` (token `observ_on`) — gated today only on `self.sight_ready`.
  - `_handle_observ_off` (token `observ_off`) — explicitly **not** gated ("OBSERV OFF needs no
    gating and no sequence", `BL-B66` §3).
  - `_handle_point`/`_start_point` (token `point`/`sight`/"what is at") — its own docstring: "the
    explicit 9K113 request." Not an eyes/binoculars alias — those are a separate `relative`-slot
    path through `_handle_scan`.
  - The `weapon == "missiles"` branch inside `engage`/`select_target`'s target-resolution handler
    (~L5192) — guns/rockets are the pilot's own ASP-17V, not gated here (correctly: that weapon
    system belongs to the pilot seat already, per `project_asp17v_not_petrovichs`).
  - `_handle_launch` (token `launch`) — `[[BL-B153]]`, 2026-12-01: *"it turns out pilot cannot
    launch ATGM, only copilot can ... Petrovich as copilot has to press the launch button."* A
    required command, not the testing aid its own code comment still calls it.
- `"Unable, <reason>"` is the closed-vocabulary convention (`belief.speech._UNABLE_TEMPLATES`,
  `render_unable`) for "heard and understood, not doable" — distinct from "say again" (not
  understood), confirmed in `BL-17.md`: *"'say again' means not understood, 'unable' means
  understood but unavailable."* Every existing sight-readiness refusal (`GUIDANCE_NOT_READY`) uses
  exactly this shape; the new seat refusal reuses it rather than inventing a second convention.
- `AttackRunState`'s alignment words (`attack_run.decide()`) and `sight_head.py`'s slew goal are
  **already two separate consumers of the same tier-1 geometry** (`body-layer/CLAUDE.md`'s own
  invariant: "the ownship-relative channel has exactly two consumers, and neither is a position" —
  speech, and `seen_world_direction` into `sight_head`). This existing split is what makes "keep the
  target, continue guidance with o'clock" (pilot seat, sight unreachable) a near-zero-code outcome:
  killing the sight-tier half (via the optic clamp above) leaves the speech half untouched, because
  nothing wires them together today.

### What I could not verify without the user

`world-model`/graph had nothing on `[[BL-B123]]` beyond the entry files themselves (the graph query
surfaced only adjacent BL-16/BL-B118/9K113 material, all already read). No DCS-internals claim in
this plan is unverified — the Mi-24P's real seat layout (gunner front, pilot rear) is not assumed;
it is read off `cockpit_mask.py`'s own "rear seat needs its own mask" framing and the explore note's
answer 2, both already settled by the user, so `investigator` was not invoked.

### Affected Modules / Files

- `body-layer/src/belief/crew_state.py` — `CrewState.seat` stops being a comment-only stub; its
  docstring's "always copilot" sentence is corrected.
- `body-layer/src/belief/crew_console.py` — `current_crew_state()` derives `seat` from
  `self.parked_flight_state.player_seat`; new seat-gate checks in `_handle_observ_on`,
  `_handle_point`, `_handle_launch`, and the `weapon == "missiles"` branch; `run_once`'s
  `flying`-driven optic clamp (actually in `body.py`, see below) widened.
- `body-layer/src/belief/speech.py` — one new `_UNABLE_TEMPLATES` entry for the seat refusal (U2
  decides the wording).
- `body-layer/src/perception/cockpit_mask.py` — `STATION_PILOT` constant plus a placeholder
  `_PILOT_MASK` entry in `COCKPIT_MASKS`, built the same "structure now, numbers later" way this
  module's own docstring already describes for `STATION_CO_PILOT`'s own history (screenshot pass →
  measured pass, never shipped silently wrong).
- `body-layer/src/perception/visibility.py` — `check_visibility()` gains a `station: str =
  STATION_CO_PILOT` keyword, replacing the hardcoded `COCKPIT_MASKS[STATION_CO_PILOT]` lookup.
- `body-layer/src/perception/naked_eye_source.py` — `NakedEyePerceptionSource` gains a `station`
  field (same per-poll-mutated shape as `self.optic`), threaded into its `check_visibility(...)`
  call.
- `body-layer/src/body.py` — `_apply_active_gaze` (or its neighbour, the function that already sets
  `source.optic`/`source.scan_plan` per poll) also sets `source.station`; the two other hardcoded
  `COCKPIT_MASKS[STATION_CO_PILOT]` reads (expected-area-look evidence, `--eyesight-view`'s rear
  cutoff) read the current station instead; `run_once`'s sight-not-ready cap (sight tier →
  binoculars) also applies when `seat != "copilot"`, the BL-16 flying clamp unchanged (Stage 3,
  amended for U4); the `advance_effectors(...)` call site passes the
  current role instead of relying on the module constant; one new gate on `attack_run` speech
  while `has_controls and seat == "pilot"` (U3: pause, not cancel).
- `body-layer/src/belief/effector_engine.py` — `advance()`/`_sequence_for()` take a `role: str`
  parameter instead of reading the module-level `PETROVICH_ROLE` constant directly (default kept
  for every existing call site that does not pass one, so every test stays byte-identical).
- No new `config/sequences/mi-24p/*.md` files — explore note point 6: the user writes pilot-seat
  procedure rules later.

### Design Overview (diagrams)

```mermaid
flowchart TB
    subgraph DCS["DCS / Export.lua (ground truth)"]
        cam["apw_seat (camera)"]
    end
    subgraph Belief["body-layer belief state"]
        ps["ParkedFlightState.player_seat\n('pilot' | 'operator' | None)"]
        cs["CrewState.seat\n('copilot' | 'pilot')\nderived each poll, never cached"]
        hc["CrewState.has_controls\n(BL-16, unrelated signal)"]
    end
    subgraph Gates["What the seat gates"]
        mask["cockpit_mask station\n(STATION_CO_PILOT | STATION_PILOT)"]
        optic["optics:\npilot seat -> no 9K113 (binoculars ok)\nflying -> naked eye only"]
        cmd["sight-family commands:\nobserv on/off, point, launch,\nengage(missiles)\n-> 'Unable.' if seat != copilot"]
        role["effector-engine role\n(sequence lookup key)"]
    end
    subgraph Effects["Downstream, already built"]
        sighthead["sight_head.py slew goal\n(never gets a sight-tier goal\nwhile optic is clamped)"]
        speech["attack_run.py o'clock words\n(unaffected by optic; new\nhas_controls-while-pilot gate)"]
        seq["effector_sequences\n(only role-matching .md files fire)"]
    end
    cam --> ps --> cs
    cs --> mask
    cs --> optic
    cs --> cmd
    cs --> role
    hc --> optic
    hc -. "new gate" .-> speech
    optic -- "is_sight_tier=False" --> sighthead
    mask --> naked["naked-eye detection\n(check_visibility)"]
    role --> seq
```

```mermaid
sequenceDiagram
    participant Player
    participant Export as Export.lua
    participant CC as CrewConsole
    participant Body as body.py poll loop
    Player->>Export: moves to copilot/operator seat
    Export->>CC: apw_seat = "operator"
    CC->>CC: seat_change() fires "seat-copilot" trigger
    Body->>Body: advance_effectors(..., role="pilot")
    Note over Body: only a petrovich-role: pilot .md file<br/>would fire here -- none exist yet, so this<br/>is correctly a no-op until the user writes one
    Body->>Body: current_crew_state().seat == "pilot"
    Body->>Body: optic clamp forces UNAIDED_OPTIC
    Note over Body: 9K113 unreachable: observ_on/point/launch/<br/>engage(missiles) all answer "unable"
    Body->>Body: attack_run.decide() still runs (speech only)
    Note over Body: o'clock callouts continue unless<br/>Petrovich also gets has_controls (U3)
```

### Co-moving Fields

Trigger (6a): `CrewState.seat` (externally written, from DCS camera via `player_seat`) and
`CrewState.has_controls` (internally written, BL-16's `flight_authority_state`) together gate three
downstream fields — the sight tier (`ConsolePerceptionRunner.optic`), the effector-engine's sequence
lookup role, and the attack-run's spoken output. None of the three is itself a phase field, but all
three are read off the seat×controls pair, so the pair's own transitions are named here rather than
left to be found by someone constructing the diverged case by hand.

| Field | Written by | Transition | Must hold true after |
|---|---|---|---|
| `CrewState.seat` | external (`player_seat`, DCS camera) | player moves pilot seat → operator seat | `seat == "pilot"`; next poll's `current_crew_state()` reflects it (never cached across polls) |
| `CrewState.seat` | external | player moves operator seat → pilot seat | `seat == "copilot"` |
| `ConsolePerceptionRunner.optic` | internal (`run_once`'s clamp) | `seat` becomes `"pilot"` | a sight tier is capped to `BINOCULAR_OPTIC` (then to `UNAIDED_OPTIC` if `has_controls`, unchanged BL-16 clamp); `is_sight_tier` is `False`; `sight_head.advance_sight_head` receives `desired_body_az_deg=None` this and every subsequent poll until `seat` returns to `"copilot"` |
| sight-family commands' gate | internal (new, this plan) | `seat` becomes `"pilot"` | `observ_on`/`observ_off`/`point`/`launch`/`engage(missiles)` all answer bare "Unable." (U1, U2) |
| effector-engine role | internal (`advance_effectors`'s new `role` arg) | `seat` becomes `"pilot"` | `_sequence_for` looks up `(AIRCRAFT, "pilot", trigger)`; every currently-shipped `.md` file (all `petrovich-role: copilot`) stops matching any trigger while this holds, a true no-op rather than a wrong-role write |
| attack-run spoken output | internal (new, this plan) | `seat == "pilot"` AND `has_controls` becomes `True` | alignment-word emission is suppressed; target and run state preserved (U3: pause) |
| attack-run spoken output | internal | `has_controls` returns to `False` while `seat == "pilot"` | emission resumes (U3: pause) |
| cockpit-mask station | internal (new, this plan) | `seat` toggles either direction | naked-eye `check_visibility`, the expected-area-look evidence check, and `--eyesight-view`'s rear-cutoff readout all read `COCKPIT_MASKS[STATION_PILOT or STATION_CO_PILOT]` matching the *current* seat, not whichever one happened to be hardcoded |

### Implementation Plan

1. **`CrewState.seat` made real.** `current_crew_state()` reads `self.parked_flight_state.
   player_seat`: `"pilot"` → `"copilot"`, `"operator"` → `"pilot"`, `None` → `"copilot"` (today's
   assumed default, preserves every existing test and mission-start behaviour). Update the
   docstring's "always copilot" sentence. **Testable without DCS**: unit tests over
   `current_crew_state()` with each of the three `player_seat` values on a fake `CrewConsole`.

2. **Per-station cockpit mask threaded through.** Add `STATION_PILOT`/`_PILOT_MASK` (placeholder
   breakpoints, clearly commented "not measured — `[[BL-B123]]` interim, pending the user's own
   cockpit measurement, same two-commit shape `STATION_CO_PILOT`'s own history already used").
   `check_visibility()` gains `station: str = STATION_CO_PILOT`; `NakedEyePerceptionSource.station`
   mirrors `self.optic`'s per-poll-mutated shape; `body.py`'s per-poll mutator (next to where it
   already sets `source.optic`) sets it from `current_crew_state().seat`; the two other hardcoded
   `COCKPIT_MASKS[STATION_CO_PILOT]` reads in `body.py` (expected-area-look evidence, eyesight-view
   rear cutoff) read the same current-station value. **Testable without DCS**: `check_visibility`
   unit tests pinning the new default parameter is byte-identical to today, plus one test per
   station with synthetic masks (mirrors `test_cockpit_mask.py`'s existing posture of never testing
   against `COCKPIT_MASKS`'s real shipped numbers).

3. **Sight unreachable outside the copilot seat; binoculars kept (U4).** *Amended 2026-12-12 by the
   main loop after U4 = yes — the original text widened the flying clamp, which would also have
   taken binoculars away in the pilot seat.* `run_once` already has a **sight-not-ready cap**
   (`body.py` ~L1468: a sight-tier optic chosen while the head will not be `free` is capped to
   `BINOCULAR_OPTIC`). Widen *that* cap's condition to `... and (not head_will_be_free or seat !=
   "copilot")`. The BL-16 flying clamp (`if flying ... → UNAIDED_OPTIC`) stays exactly as it is
   and still runs after it, so flying in either seat remains naked eye only. Result: pilot seat,
   not flying → binoculars; pilot seat, flying → naked eye; never a sight tier. `seat` is a new
   keyword on `run_once`, default `"copilot"` (true no-op for every existing caller/test, same
   posture `flying`'s own default already has); `body.py` passes `current_crew_state().seat`. No
   change to `attack_run.py` or `sight_head.py` — the existing two-consumer split (speech vs. slew)
   does the rest. **Testable without DCS**: `run_once(flying=False, seat="pilot")` with
   `decide_optic` choosing a sight tier yields `BINOCULAR_OPTIC`; `run_once(flying=True,
   seat="pilot")` yields `UNAIDED_OPTIC`.

4. **Sight-family commands answer "unable" from the pilot seat.** One new `_UNABLE_TEMPLATES` entry
   (U2 settles wording); a shared one-line check (`self.current_crew_state().seat != "copilot"`) at
   the top of `_handle_observ_on`, `_handle_observ_off` (U1: OBSERV is a copilot-seat switch —
   copilot only, both directions), `_handle_point`, `_handle_launch`, and the `weapon ==
   "missiles"` branch, in the same style the existing `GUIDANCE_NOT_READY` check already uses right
   next to each of them. Spoken reply is bare **"Unable."** (U2) — a reason-less entry in
   `_UNABLE_TEMPLATES`/`render_unable`, not a new convention. **Testable without DCS**: one
   `handle_command` test per gated token with `seat="pilot"`, asserting the exact unable text and
   that no effector write / sight-head mutation occurs.

5. **Effector-sequence role follows the seat.** `effector_engine.advance()`/`_sequence_for()` take
   `role: str = PETROVICH_ROLE` (default preserves every existing test); `body.py`'s
   `advance_effectors(...)` call passes `current_crew_state().seat`. No new sequence files.
   **Testable without DCS**: a test asserting a `petrovich-role: copilot` sequence does *not* fire
   when `role="pilot"` is passed, using the existing fixture sequence files.

6. **Attack-run speech pauses once Petrovich is actually flying as pilot.** One new condition in
   `attack_run.decide()` or the `body.py` call site draining its output (U3 answered "pause": run
   state is kept, so the gate belongs where words are emitted, not where the run ends): suppress alignment-word emission while `seat ==
   "pilot" and has_controls`. **Testable without DCS**: a `test_attack_run.py` case stepping
   `decide()` across the has_controls edge with `seat="pilot"` fixed, asserting emission stops then
   resumes, with the target unchanged.

7. **Flight test.** Everything above is unit-testable against fakes; the one thing that cannot be —
   whether `apw_seat`/`player_seat` actually reports the camera seat reliably across a live seat
   swap in a running mission, and whether the placeholder rear-seat mask produces an obviously wrong
   detection pattern worth noting before the user's own measurement replaces it. Needs a flight:
   swap seats mid-sortie, with and without an active attack run, and check the spoken "unable"s and
   o'clock callouts land as this plan describes.

### Risks & Unknowns

- **ASP-17V read access (settled 2026-11-17: "read yes, write no") is not built here, deliberately.**
  No stage reads it, and none writes it: the scope is flying and looking around (explore point 6),
  and the user rated its value low. If a later pilot-seat Lua rule needs it, it goes in there.
  Nothing in this plan makes it an effector. (Main loop, 2026-12-12, after plan-aligner's finding.)

- **`observ_off` gated too (U1, settled).** The stuck-on worry dissolves: when Petrovich is pilot
  the player sits in the copilot seat, so OBSERV is under the player's own hand.
- **Placeholder rear-seat mask is a real, if small, detection-accuracy risk** until the user
  measures it — flagged in code per Stage 2, not hidden.
- **BL-17's own vocabulary-narrowing-by-seat (D17) has zero consumers of `CrewState.seat` today** —
  confirmed by grep. Making `seat` real here does not by itself narrow the speech-to-text hint;
  that remains BL-17's own open work, now unblocked rather than done.
- **The pilot-role effector-sequence path is untested in the literal sense that no `.md` file
  exercises it** — Stage 5's test proves the *suppression* (a copilot file correctly not firing),
  but nothing proves a pilot-role file would fire correctly, since none exists. Low risk (the
  mechanism is identical to the copilot path already in production), but worth naming.
- **Reusing `render_unable`'s closed-vocabulary shape ties this plan to whatever U2 decides** — a
  wording change later is cheap (one dict entry), so this is a low-cost unknown, not a structural
  one.

### Second-order effect

Once `CrewState.seat` carries a real value, `[[BL-17]]`'s own D17 (vocabulary narrowed by seat/
state, not yet wired to anything) gains its one missing input — the next BL-17 stage can read it
directly rather than waiting on this milestone. Nothing here narrows or complicates it further.

### Decisions Requiring User Input

**Answered 2026-12-12 (user, verbatim):** *"U1 - OBSERV is a copilot seat switch - copilot only /
U2 - just "unable" / U3 - pause / U4 - yes"*. So: U1 `observ_off` is gated like `observ_on`; U2
the reply is bare "Unable."; U3 the attack run pauses (target and run state kept, o'clock calls
resume when his hands are free); U4 binoculars allowed in the pilot seat when not flying (Stage 3
amended accordingly). Questions as originally posed:

- **U1: Is `observ_off` also seat-gated, or does it stay ungated (today's "no gating at all"
  posture) so a player can still talk Petrovich out of OBSERV if a seat swap leaves it stuck on?**
  — recommend: leave it ungated; why: it is the one sight command that only ever turns something
  *off*, and gating it adds a stuck-state risk (no automatic cleanup exists yet) for no safety
  benefit.
- **U2: Exact spoken wording for the new seat refusal** (reason token `WRONG_SEAT` or similar) —
  recommend: `"Unable, wrong seat."`; why: matches the existing `_UNABLE_TEMPLATES` house style
  (`"Unable, no line of sight."`, `"Unable, on the ground."`) — short, states the reason, no extra
  words.
- **U3: What "stop guidance" means for an attack run in progress once Petrovich (now pilot) also
  gets the flight controls** — does the run's target/state persist silently (speech resumes the
  instant he gets hands free again) or does it actually end (disengage, as if the player had said
  "stop attack")? — recommend: persist/pause, not cancel; why: the user's own words name "stop
  guidance" specifically, distinct from the existing `disengage` vocabulary they already have for
  ending a run outright, and losing a tracked target to a transient hands-busy state would surprise
  the player more than a brief silence would.
- **U4 (explore note's open point, restated): in the pilot-seat-but-not-flying case, is binoculars
  actually available?** The main-loop reading in the explore notes assumes yes; this plan builds the
  mechanism (optic clamp keyed on `seat`, not a binoculars-specific carve-out) so that answering
  "no" later is a one-line change, not a design change — flagging per the task's own instruction
  that this reading is unconfirmed, not because the mechanism depends on the answer.
