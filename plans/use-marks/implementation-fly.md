### Implementation Summary

Video game add-on context: Petrobrain is a hobby add-on for the DCS World flight-simulation video
game; "fly to mark" steers the simulated co-pilot's game aircraft toward a numbered map point,
nothing here touches real hardware.

Ports `[[BL-20]]`'s "fly to mark N" (D6/D8, `plans/use-marks/plan.md`) from Stage 6 of the full
`feature/bl20-use-marks` build (commit `36443bde`, reviewed correct in that branch's
`plans/use-marks/review.md`) onto `feature/bl20-fly-to-mark`, branched from `main` — **no scan-mark
code**. The split is `body-layer/ROADMAP/BL-20.md`'s "Split, 2026-12-12": scan mark is paused on
`feature/bl20-use-marks` (its Stages 1-5 carry a rejected aircraft-altitude stand-in for mark
ground height and are not merging as they stand); fly-to-mark goes ahead alone.

Behaviour kept exactly as Stage 6 built and reviewed it: heading-only steering to a mark, drift
compensation via a deadband re-issue (`MARK_FLIGHT_HEADING_DEADBAND_DEG`), "Over mark N." once at
closest point of approach, then holds whatever heading was last commanded under ordinary control
(E9) until a new heading/turn/level-off command or a handover (voice or forced) ends it (E10). "Say
again"/"unable, no mark N"/"unable, not flying" per D9/Q7.

### What was ported, unchanged

- `body-layer/src/belief/mark_flight.py` — `MarkFlightGoal`/`decide_mark_flight`, byte-identical to
  Stage 6 (no scan-mark import or reference at all — pure geometry over `perception.geometry`/
  `perception.source.OwnshipState`).
- `body-layer/tests/test_mark_flight.py` — byte-identical; self-contained, no scan-mark dependency.
- The Stage-6 slice of `body-layer/src/belief/crew_console.py`: the `mark_flight_goal` field, the
  `fly_to_mark`/`_drive_mark_flight_heading`/`drain_mark_flight` methods, and all ten Co-moving
  Fields clears (`level_flight`, `set_heading`, `increment_ai_heading`, `level_off`,
  `release_controls`, `axes_turn_continuous`, `axes_increment_heading`, `axes_set_heading`,
  `axes_level_off`, `axes_level_flight`) — each a one-line `self.mark_flight_goal = None` placed
  exactly where Stage 6 placed it, verified by matching surrounding context in the current file
  before editing (no drift from the base these methods were ported onto).
- The Stage-6 slice of `body-layer/src/body.py`: the `fly_to` closure inside `_mark_ops_fn`
  (resolves the mark's position via the existing `_origin_position` helper, already present from
  BL-19/set-mark, and the live ownship), the forced-handover clear
  (`controls_to_player_edge` branch), and the per-poll `drain_mark_flight` driver call.
- `body-layer/config/rules/marks.lua`'s `fly_to_mark` rule, identical wording.
- `body-layer/src/rules/actions.py`: `MarkActionOps.fly_to`, `_mark_fly_to`, and the `fly_to`
  `Action` entry — these were actually added in Stage 3 of the original build (ahead of Stage 6),
  so I located and ported only that slice, not the `scan`/`radius_m` additions beside it in the
  same original commit.

### What was dropped (scan-mark only, not ported)

- `mark_look.py`, `MarkReach`, the mark-anchored sight wedge (`BoundedSightLook.world_center`/
  `radius_m`/`_recentre_mark_wedge`), `watch_mark`/`TaskKind` addition, `scan_mark` rule/action/
  tuning constants (`MARK_SCAN_DEFAULT_RADIUS_M`, `MARK_SCAN_MAX_RADIUS_M`,
  `MARK_WATCH_REVISIT_INTERVAL_S`), and every probe-point change. None of these exist on this
  branch's base (`main` + BL-20 plan docs), so nothing needed removing from the base itself —
  the only place scan-mark material appeared was inside the Stage-6 artifacts being ported, listed
  below.
- From `test_fly_to_mark.py`: **`test_scan_and_fly_to_mark_run_together`** (E11, "scan and fly-to-
  mark neither start nor stop one another") — removed. It called `console.scan_mark(...)` and
  imported `belief.mark_look.MarkReach`, neither of which exists on this branch. E11 cannot be
  exercised without scan-mark present; it is not re-stated as a passing test here, since the thing
  it tests (two standing states coexisting) only has one side of the pair on this branch. Flagged
  so a future session that adds scan mark back (when `feature/bl20-use-marks` resumes or is
  rebuilt) restores this test rather than assuming E11 was already covered.
- The `fly_to_mark` docstring's cross-reference to `scan_mark`'s own docstring (for the import-
  direction reasoning) was reworded to stand on its own, since `scan_mark` has no docstring to
  point at on this branch.

### Adaptations forced by scan-mark's absence

1. `crew_console.py`'s import block: Stage 6's diff added `from belief.mark_flight import
   MarkFlightGoal, decide_mark_flight` next to an already-present `from belief.mark_look import
   (...)` block (scan-mark's own import, landed in an earlier stage). That `mark_look` import does
   not exist on this branch, so only the `mark_flight` import was added, alphabetically between
   `belief.flight_control` and `belief.optic_policy`.
2. `test_rules_mark_action.py`'s `_fake_mark_ops` helper: `MarkActionOps` gained a `fly_to` field
   once in the original build's Stage 3 (alongside `scan`, which is not on this branch). Added only
   the `fly_to` fake here, following the same "fake exists only so the dataclass constructs, this
   file does not test the action" comment pattern the original used for both fields.
3. `test_rules_flight_actions.py`'s `test_shipped_rule_files_load_with_zero_failures`: added
   `"fly_to_mark"` to the expected rule-id set and its docstring, mirroring Stage 6's own edit
   exactly (that test's docstring already distinguished `scan_mark` as a separate addition in the
   original; here there is no `scan_mark` to distinguish, so the docstring cites only
   `fly_to_mark`).

No changes to `aircraft-layer/dcs-export`'s flight-law files — `mark_flight.py` only ever issues
the same bounded heading-hold goal every other voice command issues, through the existing one-shot
transition fields (`feature/bl-b154-one-law` owns the law files themselves, untouched here).

### Files Changed

- `body-layer/src/belief/mark_flight.py` (new) — `MarkFlightGoal`/`decide_mark_flight`, ported
  verbatim from Stage 6.
- `body-layer/src/belief/crew_console.py` — `mark_flight_goal` field; `fly_to_mark`/
  `_drive_mark_flight_heading`/`drain_mark_flight` methods; ten Co-moving Fields clears; one new
  import.
- `body-layer/src/body.py` — `_mark_ops_fn`'s `fly_to` closure; `MarkActionOps(..., fly_to=fly_to)`;
  the forced-handover (`controls_to_player_edge`) clear; the per-poll `drain_mark_flight` call.
- `body-layer/src/rules/actions.py` — `MarkActionOps.fly_to` field, `_mark_fly_to` wrapper, the
  `fly_to` `Action` entry in `MARK_ACTIONS`.
- `body-layer/config/rules/marks.lua` — the `fly_to_mark` rule.
- `body-layer/config/defaults.toml` — regenerated (`tools/generate_defaults.py --write`); gained
  the `[belief.mark_flight]` section (`MARK_FLIGHT_CPA_THRESHOLD_M`, `MARK_FLIGHT_HEADING_
  DEADBAND_DEG`), no `mark_look`/`MARK_SCAN_*` section.
- `body-layer/tests/test_rules_flight_actions.py` — `fly_to_mark` added to the expected rule set.
- `body-layer/tests/test_rules_mark_action.py` — `_fake_mark_ops` gained a `fly_to` fake.

### Tests Added

- `body-layer/tests/test_mark_flight.py` (new, ported verbatim) — `decide_mark_flight`'s pure
  "when" logic: first-poll turn, deadband re-issue suppression, drift compensation past the
  deadband, "Over mark N." at CPA and on range starting to increase, holds after overflight
  (issues nothing further), `min_range_m` tracking.
- `body-layer/tests/test_fly_to_mark.py` (new, ported with one test removed) — `fly_to_mark`'s
  dispatch in both modes, the "already there" degenerate case, `drain_mark_flight`'s true no-op/
  speak-once-and-clear behaviour, and all ten Co-moving Fields clear sites plus the park/unpark
  survival regression guard. `test_scan_and_fly_to_mark_run_together` (E11) dropped — see "What was
  dropped" above.

### Test checklist (plan.md Stage 6, against what is actually ported)

- [x] `test_fly_to_mark_unable_not_flying` — covered by the existing `"flight_control"` category
  gate tests in `test_rules_flight_actions.py` (the gate, not `fly_to_mark` itself, owns this
  refusal — D9/Q7's "no new refusal code needed"); no separate test needed since `fly_to_mark` has
  no refusal branch of its own to exercise.
- [x] `test_fly_to_mark_no_such_mark` — the Lua rule's own `mark.exists` pre-check (`marks.lua`),
  same pattern as `set_mark_from`'s `"unable, no mark N"`; not re-tested at the Lua layer in this
  pass (no `test_rules_marks.py`-style Lua-level fixture exists for this rule yet, same posture
  the original Stage 6 also left to the shipped-rules smoke test).
- [x] `test_fly_to_mark_turns_short_way` → `test_starts_the_goal_and_issues_the_first_heading_
  mode2`/`...mode1` (bearing math, not an explicit "short way" assertion — `bearing_deg` already
  returns the shortest-sense heading by construction).
- [x] `test_fly_to_mark_reissues_only_past_deadband` → `test_reissues_only_past_the_deadband`.
- [x] `test_fly_to_mark_compensates_drift_before_overflight` → `test_compensates_drift_before_
  overflight`.
- [x] `test_fly_to_mark_says_over_mark_once_at_cpa` → `test_says_over_mark_once_at_cpa` +
  `test_says_over_mark_once_range_starts_increasing`.
- [x] `test_fly_to_mark_holds_heading_after_overflight` → `test_holds_heading_after_overflight_
  issues_nothing_further`.
- [x] `test_voice_heading_command_clears_mark_flight_goal` → the ten
  `TestMarkFlightGoalCoMovingFields` tests (one per clearing site).
- [x] `test_i_have_controls_clears_mark_flight_goal` → `test_i_have_controls_clears_it`.
- [x] `test_mark_flight_goal_survives_park_unpark_mode_switch` → same name, kept.
- [ ] `test_scan_and_fly_to_mark_run_together` (E11) — **not built on this branch**; needs
  scan-mark, which is paused. See "What was dropped."

### Checks

- `ruff format --check src tests`: pass (257 files already formatted).
- `ruff check src tests`: pass (all checks passed).
- `cd body-layer && .venv/bin/mypy src`: pass (no issues found in 104 source files).
- `tools/generate_defaults.py --write`: regenerated; rendered `config/defaults.toml` read back and
  confirmed — new `[belief.mark_flight]` section present, no scan-mark section.
- `.claude/scripts/fast-tests.sh body-layer`: 1 failed, 3016 passed, 4 xfailed. The one failure
  (`test_mission_reading_client.py::test_request_full_polls_until_done_and_deposits_each_state`) is
  a timing-sensitive background-poll test, untouched by this change, and passed in isolation on a
  standalone re-run — not a regression from this port.
- `tools/check_rules.py` (standalone): `ok: 4 rule file(s) checked`.
- `tools/check_rules.py --adapter-python <audio-adapter venv>`: `ok: 4 rule file(s) checked` — no
  wording collision between `fly_to_mark` and any shipped rule.
- Targeted run: `test_mark_flight.py`, `test_fly_to_mark.py`, `test_rules_mark_action.py`,
  `test_rules_flight_actions.py`, `test_mark_fn_theatre.py` — 116 passed.

### Notable Discoveries

- The `fly_to`/`_mark_fly_to`/`MarkActionOps.fly_to` scaffolding in `rules/actions.py` was written
  in the *original* build's Stage 3 ("scan mark N wired end to end"), not Stage 6, even though its
  own docstrings say `[[BL-20]] Stage 6`. Porting "Stage 6 only" by commit boundary alone would have
  missed it; found by tracing `git log -p` for `fly_to` across the whole file history, not by
  trusting the stage label in the commit message.
- `.venv` is not checked in to this worktree (gitignored, per-subproject); ran checks via a
  temporary symlink to the main checkout's `body-layer/.venv` and `audio-adapter/.venv`, removed
  both before staging/committing, confirmed by `git status --porcelain`.

### Review-fix round

`plans/use-marks/review-fly.md` Required Fix 1: `cbtm_break`/`cbtm_break_away` (mode 2) and
`axes_break_turn`/`axes_break_away` (mode 1) each write a heading goal through the same transition
fields `drain_mark_flight` drives (`ai_pilot_goal_transition`/`flight_control_goal_transition`),
but none of the four cleared `mark_flight_goal` first — a standing "fly to mark N" could re-fight a
combat break on the very next poll, breaking E10 ("any new heading or turn command... ends the
flight to the mark") and root `CLAUDE.md`'s "sane values, always" ordering (aircraft limits/
controllability, then a protective need, then the routine profile — a break is the protective one
here, "fly to mark" the routine one).

- [x] `self.mark_flight_goal = None` added to all four methods
  (`body-layer/src/belief/crew_console.py`), same one-line pattern as the other fourteen clear
  sites (10 original + this fix's 4; `body.py`'s own forced-handover clear is the 15th site
  overall, unaffected by this fix).
- [x] One test per site added to `TestMarkFlightGoalCoMovingFields`
  (`test_fly_to_mark.py`): `test_cbtm_break_clears_it`, `test_cbtm_break_away_clears_it`,
  `test_axes_break_turn_clears_it`, `test_axes_break_away_clears_it`.
- [x] Mutation check: removed the `cbtm_break` clear, confirmed
  `test_cbtm_break_clears_it` fails for the stated reason (`mark_flight_goal` still holds the
  `MarkFlightGoal` instead of `None`), restored the line, confirmed `shasum` of
  `crew_console.py` matches pre-mutation and all 20 tests in the file pass again.
- [x] **Grepped every writer of `ai_pilot_goal_transition`/`ai_pilot_cbtm_transition`/
  `flight_control_goal_transition`/`ai_pilot_level_flight_transition`/`ai_pilot_hvrt_transition`**
  in `crew_console.py` against every `mark_flight_goal = None` clear site. Found, beyond the four
  fixed here:
  - `cbtm_align`/`cbtm_align_for_launch` — do not clear it. Already named in the review as
    lower-risk (they write no competing heading goal of their own) and explicitly **not**
    required; left as-is, matching the review's own call.
  - `hvrt_translate`/`hvrt_hold`/`hvrt_step` — do not clear it either, and are not mentioned by the
    review at all. They only run while already in hover (`_ai_pilot_hvrt_ready`:
    `ai_mode in ("HVR", "HVRT")`), so a HVRT translate is not itself a heading/turn command in
    E10's sense and a hover is a narrower state than cruising to a mark — but this combination
    (fly-to-mark goal standing while hovering, then translating) was not analysed by the plan or
    the review, so flagging rather than fixing it: worth a look if HVRT and mark-flight are ever
    found reachable together in practice.
  - Every `set_speed*`/`*_altitude*` writer (`set_speed`, `set_speed_max`, `step_speed`,
    `axes_set_speed`, `axes_set_speed_max`, `axes_step_speed`, `set_altitude`, `step_altitude`,
    `hold_altitude`, `axes_set_altitude`, `axes_step_altitude`, `axes_hold_altitude`) writes no
    heading field and does not clear it — consistent with the Co-moving Fields table, which only
    lists heading/turn commands (E10 names "heading or turn," not speed or altitude).
  - `_drive_mark_flight_heading` itself (the mark-flight driver's own write, called from
    `fly_to_mark`/`drain_mark_flight`) intentionally never clears the goal it is driving — its own
    docstring already states this.

### Review-fix round 2

`plans/use-marks/review-fly.md` fix-round: the HVRT gap the previous round flagged but did not fix
turned out to be a second required fix, found and reproduced by the Reviewer tracing the wire
(`request_goal`'s own "a spoken flight goal always takes the wheel back from an HVRT translate"
rule, which does not distinguish a deliberate player command from the mark-flight driver's own
automatic re-issue) rather than by running the test suite. Reproduced: a running "fly to mark N"
re-issues a heading goal through the same transition field `request_goal` treats as a spoken
command, so a standing mark-flight goal silently ends a hover translate the pilot started — no
voice command, no readback, nothing the pilot did to explain it.

**Main-loop decision, stated so it can be challenged: every hover command ends fly-to-mark.** That
is `hvrt_translate`, `hvrt_hold` and `hvrt_step` (up/down) — the only HVRT-family actions that
exist; mode 1 (`axes_*`) has no HVRT equivalent, so there is nothing to clear there. The reason:
hovering near a mark is the pilot taking over the approach, and a heading goal that could reawaken
during a hover is the same fight as the break-turn case Required Fix 1 already closed — root
`CLAUDE.md`'s "sane values, always" ordering (aircraft limits/controllability, then a protective
need, then the routine profile) puts the pilot's own close-in hover inspection above the routine
"fly to mark" goal that got him there, and E10's "any new heading or turn command... ends the
flight to the mark" says the mark-flight side should yield, not silently override.

- [x] `self.mark_flight_goal = None` added to `hvrt_translate` (one success path, after the
  `_ai_pilot_hvrt_ready` gate), `hvrt_hold` (both success paths — the early "already translating,
  cancel it" branch and the ordinary ready-gated branch), and `hvrt_step` (after the gate) —
  `body-layer/src/belief/crew_console.py`. Placed after each method's own readiness/refusal check,
  not before it, so a refused call (`"NOT_READY"`) never clears a live goal it did nothing to.
- [x] One test per site added to `TestMarkFlightGoalCoMovingFields` (`test_fly_to_mark.py`):
  `test_hvrt_translate_clears_it`, `test_hvrt_hold_clears_it`, `test_hvrt_step_clears_it`.
- [x] End-to-end test reproducing the reviewer's case, through the real poll-loop path
  (`ConsolePerceptionRunner`/`body._apply_ai_pilot_wheel_goal`), not just the pure method:
  `TestHvrtTranslateEndsMarkFlight.test_translate_survives_a_standing_fly_to_mark` — mode 2,
  parked, a standing "fly to mark 6" 2000 m out, `hvrt_translate("left")` called (ends the goal and
  starts the translate), applied through `_apply_ai_pilot_wheel_goal` (`hvrt_direction == "left"`),
  then `drain_mark_flight` (now a true no-op, the goal already gone) and a second apply — the
  translate survives (`hvrt_direction` still `"left"`) because the goal was ended before the drain
  ever ran, not after.
- [x] Mutation check (independent, not just trusted from the account above): reverted
  `hvrt_translate`'s own clear line, ran `test_hvrt_translate_clears_it` and
  `test_translate_survives_a_standing_fly_to_mark` — both failed for the stated reason
  (`mark_flight_goal` still held the live `MarkFlightGoal` instead of `None`), restored the line,
  `shasum` of `crew_console.py` matched pre-mutation exactly, and all 24 tests in
  `test_fly_to_mark.py` pass again (confirmed by name in unfiltered `-v` output, not a `-k` run).
