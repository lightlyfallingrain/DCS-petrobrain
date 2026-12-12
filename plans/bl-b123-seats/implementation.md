# BL-B123 — Pilot and copilot seats: implementation

Video game add-on context: Petrobrain is a hobby add-on for the DCS World flight-simulation video
game; the seats, the 9K113 and attack runs named below are simulated Mi-24P cockpit systems, not
real hardware.

Stages 1-6 of `plans/bl-b123-seats/plan.md` implemented. Stage 7 (flight test) deliberately not
attempted — noted at the end.

### Implementation Summary

**Stage 1 — `CrewState.seat` made real.** `CrewConsole.current_crew_state()` derives `seat` from
`self.parked_flight_state.player_seat`: `"operator"` (player in front seat) → Petrovich is
`"pilot"`; `"pilot"` (rear seat) or `None` (unknown/pre-mission-start) → `"copilot"`, today's
long-standing default, unchanged. `CrewState`'s own docstring updated to drop the "always copilot"
sentence.

**Stage 2 — per-station cockpit mask threaded through**, split into two commits per the
mechanism/calibration rule:
- 2a: `STATION_PILOT` constant added to `perception.cockpit_mask` (name only).
- 2b: placeholder `_PILOT_MASK`/`COCKPIT_MASKS[STATION_PILOT]` entry, explicitly flagged "not
  measured" — a copy of the measured co-pilot mask's breakpoints, chosen as a conservative interim
  rather than a wider-open guess, pending the user's own rear-seat measurement.

Then the mechanism commit: `check_visibility` gained a `station: str = STATION_CO_PILOT` keyword;
`NakedEyePerceptionSource` gained a `station` field (same per-poll-mutated shape as `.optic`);
`body._apply_active_gaze` gained a `station` keyword, set on the source in the same loop as
`.optic`; `ConsolePerceptionRunner` gained a `station` field (mirroring `.optic`) so `body.py`'s
two other hardcoded `COCKPIT_MASKS[STATION_CO_PILOT]` reads (expected-area-look evidence,
`--eyesight-view`'s rear-cutoff readout) read `runner.station` instead.

**Stage 3 — sight unreachable outside the copilot seat, binoculars kept (U4 = yes).**
`ConsolePerceptionRunner.run_once` gained a `seat: Literal["pilot", "copilot"] = "copilot"`
keyword. The pre-existing sight-not-ready cap (`optic → BINOCULAR_OPTIC` when the head will not be
free) widened to `... and (not head_will_be_free or seat != "copilot")`. The BL-16 flying clamp
(`optic → UNAIDED_OPTIC` while `flying`) is unchanged and still runs after it. `runner.station` is
set alongside `runner.optic` right after this cap resolves.

**Stage 4 — 9K113-family commands answer bare "Unable." outside the copilot seat.** One new
`_UNABLE_TEMPLATES["PILOT_SEAT"] = "Unable."` entry (U2). Seat check (`current_crew_state().seat
!= "copilot"`) added as the first line of `_handle_observ_on`, `_handle_observ_off` (U1: gated
too), `_handle_point`, `_handle_launch`, and `_handle_engage`'s `weapon == "missiles"` branch
(checked ahead of the pre-existing readiness gate, so the readiness refusal is never given as the
wrong reason). `_handle_launch`'s stale "Testing aid" docstring opener corrected per `[[BL-B153]]`'s
own finding that it is now a required command.

**Stage 5 — effector-sequence role follows the seat.** `effector_engine.advance`/`_sequence_for`
gained a `role: str = PETROVICH_ROLE` keyword (default preserves every existing caller).
`body.py`'s one `advance_effectors` call site passes a **freshly read**
`crew_console.current_crew_state().seat` — not the earlier `_crew_state_before_poll` the `flying`
clamp deliberately reads one poll stale — because the `SEAT_PILOT`/`SEAT_COPILOT` triggers fire a
few lines earlier in the *same* poll, off this same poll's own `parked_flight_state` update; using
the stale value made the role lookup disagree with the trigger that just fired (see "Notable
Discoveries").

**Stage 6 — attack-run guidance pauses, not cancels, while Petrovich is pilot and flying (U3).**
`drain_attack_run` reuses the existing scheduler-occupancy suppression branch (revert to the prior
`state`, not `decide()`'s `new_state`) whenever `current_crew_state()` has `seat == "pilot" and
has_controls` — target, run state and `last_spoken_*` are all preserved untouched, and emission
resumes the first tick his hands are free again.

### Deviation from the plan, with reason

None beyond the two deliberate amendments already recorded in `plan.md` itself (Stage 3's U4
widening, Stage 4/6's U1-U3 wording) — those were made by the main loop before this Implementer run
started and are not deviations introduced here.

### Files Changed
- `body-layer/src/belief/crew_state.py` — docstring: `seat` is real, not a stub.
- `body-layer/src/belief/crew_console.py` — `current_crew_state()` derives `seat`; seat gates on
  `_handle_observ_on`/`_handle_observ_off`/`_handle_point`/`_handle_launch`/`_handle_engage`'s
  missiles branch; `drain_attack_run`'s pause gate.
- `body-layer/src/belief/speech.py` — `_UNABLE_TEMPLATES["PILOT_SEAT"]`.
- `body-layer/src/perception/cockpit_mask.py` — `STATION_PILOT`, placeholder `_PILOT_MASK`.
- `body-layer/src/perception/visibility.py` — `check_visibility(station=...)`.
- `body-layer/src/perception/naked_eye_source.py` — `NakedEyePerceptionSource.station` field.
- `body-layer/src/belief/effector_engine.py` — `advance`/`_sequence_for` take `role`.
- `body-layer/src/body.py` — `ConsolePerceptionRunner.station`; `run_once(seat=...)`;
  `_apply_active_gaze(station=...)`; the two hardcoded mask reads; `advance_effectors(role=...)`.
- Test files: `test_crew_console.py`, `test_crew_console_launch.py`, `test_cockpit_mask.py`,
  `test_visibility.py`, `test_naked_eye_source.py` (field-coverage bucket only),
  `test_effector_engine.py`, `test_body.py` (new tests plus mechanical `run_once`/`advance`
  fake-signature updates and one fixture correction — see "Notable Discoveries").

### Tests Added
- `TestCurrentCrewStateSeat` (3) — seat derivation from `player_seat`.
- `test_cockpit_masks_has_an_entry_for_both_stations` — mechanism-only presence check.
- `test_station_selects_which_cockpit_mask_applies` — `check_visibility`'s `station` selection,
  via two synthetic masks (never the shipped numbers).
- `test_apply_active_gaze_sets_station_default_copilot` / `..._sets_station_from_argument`.
- `test_run_once_pilot_seat_caps_sight_to_binoculars_not_flying` /
  `..._flying_still_caps_to_naked_eye` / `..._copilot_seat_default_sight_unaffected`.
- `test_observ_on_refused_from_the_pilot_seat` / `test_observ_off_refused_from_the_pilot_seat`.
- `test_engage_missiles_refused_from_the_pilot_seat`.
- `test_point_refused_from_the_pilot_seat`.
- `test_launch_refused_from_the_pilot_seat`.
- `test_role_other_than_copilot_does_not_fire_a_copilot_sequence` /
  `test_role_defaults_to_copilot_a_true_no_op`.
- `test_drain_attack_run_pauses_while_pilot_seat_and_flying` /
  `..._resumes_once_hands_are_free_again`.

### Checks
(body-layer only touched)
- `ruff format --check`: pass
- `ruff check`: pass
- `mypy src` (strict, run from inside `body-layer`): pass, 104 source files
- `pytest` full suite (`.claude/scripts/fast-tests.sh body-layer`, parallel via xdist): 3455 passed,
  4 xfailed

### Notable Discoveries

1. **The plan's own "two other hardcoded `COCKPIT_MASKS[STATION_CO_PILOT]` reads in `body.py`"
   undercounted the set.** `grep` found three more outside `body.py`: `belief/contacts.py`'s
   `_callout_may_speak` (the callout-observability grace gate), `belief/attack_run.py`'s tier-1
   "masked" check, and `belief/crew_console.py`'s rear-hemisphere report-label derivation. All three
   currently read the same numbers `STATION_PILOT`'s placeholder entry copies from
   `STATION_CO_PILOT`, so there is **no observable behaviour difference yet**. Once the user's real
   rear-seat measurement replaces the placeholder, these three will silently keep using the
   co-pilot's numbers for a player in the pilot seat while the naked-eye detection gate (now
   correctly station-aware) disagrees with them. Left unthreaded here — fixing all three would mean
   widening `ContactStore.tick`'s `ownship`-carrying call chain, `AttackRunState.decide`, and
   `CrewConsole`'s report path with a `station`/`seat` parameter each, which is beyond this plan's
   stated Affected Files. **Recommend a follow-up BL-B123 stage or backlog item** once the real
   mask measurement lands, since that is the moment the gap becomes observable rather than
   theoretical.

2. **`advance_effectors`'s `role` needed a *fresh* read, not the pre-poll `CrewState` the `flying`
   clamp deliberately uses.** `run_once(seat=...)` intentionally reads `CrewState` *before* this
   poll's own `parked_flight_state` update (the existing one-poll lag `flying` already accepts, so
   a flight-control dispatch mid-flight is never raced). But the `SEAT_PILOT`/`SEAT_COPILOT`
   triggers fire later in the *same* poll, off the just-updated `parked_flight_state` — so using the
   stale pre-poll seat for `advance_effectors`'s `role` made a seat-change trigger fire in a poll
   whose own sequence-file role lookup disagreed with it (caught by
   `test_seat_changes_fire_seat_copilot_then_seat_pilot` going red). Fixed by reading
   `crew_console.current_crew_state().seat` fresh at the `advance_effectors` call site instead.

3. **One existing test's fixture encoded an implicit "role is always copilot" assumption.**
   `test_seat_changes_fire_seat_copilot_then_seat_pilot`'s own `_effector_config_with_seat_sequences`
   keyed *both* its `SEAT_COPILOT` and `SEAT_PILOT` synthetic sequence files under
   `PETROVICH_ROLE` ("copilot") — correct for `SEAT_PILOT` (which fires when Petrovich *becomes*
   copilot), wrong for `SEAT_COPILOT` (which fires when Petrovich becomes *pilot*). Updated the
   fixture to key `SEAT_COPILOT` under role `"pilot"` instead, matching the role Petrovich actually
   has when that trigger fires — the fixture's purpose is proving the trigger-dispatch mechanism
   works for *some* role, not standing in for production content (no real `seat-copilot.md` ships
   yet, per the plan's own note). This is a mechanical adaptation forced by Stage 5's own design
   change, not a loosening of the test's intent.

4. **Four other `run_once`/`advance` call sites in `test_body.py` needed their fake-signature
   widened** (`flaky_run_once`, `counting_run_once`, four `lambda flying=False: None` monkeypatches)
   once `run_once` gained its new `seat` keyword — these fakes replace `runner.run_once` wholesale
   and have no `**kwargs` catch-all, so a new keyword argument on the real method is a hard
   `TypeError` against them. Mechanical, not a behaviour change.

### What the Stage 7 flight must check

Everything above is unit-tested against fakes; the two things that cannot be:

1. **Does `apw_seat`/`player_seat` actually report the camera seat reliably across a live seat
   swap in a running mission** — swap seats mid-sortie (both directions), with and without an
   active attack run, and confirm:
   - Player moves to the front/operator seat: Petrovich loses the 9K113 and binoculars immediately
     (naked eye only while flying, binoculars allowed once level/hands-free); any 9K113 command
     ("observ on", "point", "launch", "engage ... missiles") answers "Unable."; an engaged attack
     run keeps its target and continues o'clock callouts until the player hands Petrovich the
     controls, at which point the callouts stop; handing controls back resumes them.
   - Player moves back to the rear/pilot seat: Petrovich regains the 9K113/binoculars/all commands
     immediately; any `seat-pilot` effector sequence (currently just `p_spuu_power on`) fires once.
2. **Does the placeholder rear-seat mask produce an obviously wrong detection pattern** worth
   flagging before the user's own measurement replaces it — fly a naked-eye scan from the front
   seat and see whether anything looks implausible (too permissive or too restrictive) against
   what the cockpit view actually shows.
