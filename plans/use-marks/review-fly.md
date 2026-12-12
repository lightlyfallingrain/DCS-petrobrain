### Review Summary

Video game add-on context: Petrobrain is a hobby add-on for the DCS World flight-simulation video
game; "fly to mark" steers the simulated co-pilot's game aircraft toward a numbered map point,
nothing here touches real hardware.

Reviewed `feature/bl20-fly-to-mark` (merged to `b7241082` from `main`/`cad9a332`) against Stage 6
of the full build (`36443bde`, already reviewed correct on `feature/bl20-use-marks`), the plan's
D6/D8 and Co-moving Fields table, Amendment 1's readback, and `alignment.md`'s E8-E11. This is a
**port**: the question asked throughout was fidelity (same behaviour, nothing missing, no
scan-mark leakage), not a re-review of Stage 6's own design — one exception noted below, which is
a live gap found while checking "co-moving state fields stay consistent across every transition"
and is flagged because it matters for this merge regardless of which branch introduced it.

**Full read.** `mark_flight.py`, `crew_console.py`'s diff, `body.py`'s diff, `actions.py`,
`marks.lua`, both test files, `test_rules_mark_action.py`/`test_rules_flight_actions.py`'s diffs,
and `defaults.toml`'s rendered new section were all read in full, not sampled. Grepped every write
site of `mark_flight_goal` directly (not trusting the plan's or implementation note's own count)
and cross-checked against every other method that writes `ai_pilot_goal_transition`/
`flight_control_goal_transition`/`ai_pilot_cbtm_transition` in `crew_console.py`, which is what
surfaced the one required fix below.

Port fidelity: confirmed. `mark_flight.py`/`test_mark_flight.py` are byte-identical to Stage 6.
`decide_mark_flight`'s pure logic, the ten Co-moving Fields clear sites (grepped and counted: 10
in `crew_console.py` + 1 forced-handover in `body.py` = 11, matching the plan's table exactly),
the readback wording ("Turning to mark N, heading HHH." / "Over mark N." / "Unable, no mark N." /
"Unable, not flying."), the deadband/CPA tuning constants rendering in `defaults.toml`, and the
`fly_to` action/rule slice are all present and correctly adapted. No `mark_look`, `scan_mark`,
`watch_mark`, `MarkReach`, or scan-mark `world_center` (`BoundedSightLook`'s own field) symbol
exists anywhere in `src/`, `tests/`, or `config/rules/` — the only `world_center` occurrences are
`MarkFlightGoal`'s own, unrelated field of that name. `test_scan_and_fly_to_mark_run_together`
(E11) is correctly dropped with a clear note rather than silently omitted or faked.

### Required Fixes

1. **A CBTM break turn/break away does not end a standing "fly to mark N," so the mark-flight
   driver can re-fight an evasive maneuver on the very next poll.** `cbtm_break`/`cbtm_break_away`
   (mode 2, `crew_console.py:5559,5573`) and `axes_break_turn`/`axes_break_away` (mode 1,
   `:5883,5912`) all write a heading goal through the same transition fields `_drive_mark_flight_
   heading` uses (`ai_pilot_goal_transition`/`flight_control_goal_transition`), but none of the
   four clears `mark_flight_goal` first. Mode 2's own F-P7 "a break always wins" logic
   (`decide_ai_pilot_wheel`, applied in `body.py` around line 4430) drops the *AiPilotWheelGoal*
   the break interrupts, but never touches `crew_console.mark_flight_goal` — a separate field. So:
   fly to mark 6 is commanded, a threat appears, the pilot (or Petrovich, mode-2) calls "break turn
   left" — the break's own heading goal is applied this poll, but `mark_flight_goal` is still
   live, and the next poll's `drain_mark_flight` sees the bearing to the mark has drifted well past
   `MARK_FLIGHT_HEADING_DEADBAND_DEG` (a break is a 90-180° heading change) and re-issues a heading
   back toward the mark, overwriting the break's own goal. This is exactly the "Sane values,
   always" ordering root `CLAUDE.md` states (aircraft limits/controllability, then a protective
   need, then the routine profile): "fly to mark" is the routine profile and a combat break is the
   protective one, and right now the routine one can override the protective one one poll later.
   It is also E10's own stated expectation ("Any new heading or turn command... ends the flight to
   the mark") — a break is a turn command and is not in the Co-moving Fields table's clear list.
   **This predates `[[BL-20]]` entirely** (`cbtm_break`/`axes_break_turn` landed in commits
   `29653f3b`/`5fe44225`, both long before BL-20's plan existed) and is equally present, unfixed,
   on the paused `feature/bl20-use-marks` Stage 6 this branch ported from — it is not something the
   port introduced. It is flagged here as a required fix rather than deferred because this is the
   branch actually merging: add `self.mark_flight_goal = None` to all four methods (same one-line
   pattern as the other ten sites), with a test per site in
   `TestMarkFlightGoalCoMovingFields` (`test_fly_to_mark.py`). `cbtm_align`/`cbtm_align_for_launch`
   are lower-risk (they do not write a competing heading goal directly) and are not required, but
   worth a look while in the file.

### Optional Refinements

- The degenerate "already there" result hard-codes `"heading_deg": 0` (`crew_console.py`, `fly_to_
  mark`) rather than omitting the key or using the actual (near-zero-range, undefined) bearing.
  Harmless — the rule only reads `already_there` in that branch — but a reader skimming the
  returned dict could mistake `0` for "due north" rather than "not meaningful." A comment or
  `None` would be slightly clearer. Not worth a fix for this alone.
- `implementation-fly.md`'s "Notable Discoveries" entry about `fly_to`/`_mark_fly_to` actually
  landing in the original build's Stage 3 (not Stage 6) despite the docstring saying Stage 6 is a
  good catch and worth keeping as-is; no action needed, noting only that it is accurate and matches
  what this review found in `actions.py`'s diff.

### Verdict

APPROVED WITH MINOR FIXES

### Fix-round review

Video game add-on context: Petrobrain is a hobby add-on for the DCS World flight-simulation video
game; nothing in this check touches real hardware.

Reviewed the fix round addressed in commit `873b3b68`, logged in `plans/use-marks/
implementation-fly.md` "Review-fix round" — Required Fix 1 (the four CBTM/axes break methods not
clearing a standing `mark_flight_goal`).

**Required Fix 1 — confirmed fixed, all four sites.** `self.mark_flight_goal = None` is now the
first line of `cbtm_break`/`cbtm_break_away` (`crew_console.py:5578`/`5588`) and
`axes_break_turn`/`axes_break_away` (`:5925`/`5947`), each with a docstring addition naming the
review fix and citing E10. One test per site in `TestMarkFlightGoalCoMovingFields`
(`test_fly_to_mark.py`): `test_cbtm_break_clears_it`, `test_cbtm_break_away_clears_it`,
`test_axes_break_turn_clears_it`, `test_axes_break_away_clears_it` — all four read and all four
correctly construct a live `MarkFlightGoal`, call the method, assert `None`.

**Mutation proof, re-run independently** (not just trusted from the implementation note):
reverted `cbtm_break`'s own clear line, ran `test_cbtm_break_clears_it` — failed for the stated
reason (`MarkFlightGoal(mark_index=6, ...) is None` assertion, the field still holding the live
goal instead of `None`), restored the line, `shasum` of `crew_console.py` matched pre-mutation
exactly, and all 20 tests in `test_fly_to_mark.py` pass again. Matches the implementation note's
own account.

**HVRT translate/hold/step — a second required fix, found by tracing the wire, not by running the
test suite.** The implementer's own flag ("flagging rather than fixing it... worth a look") turns
out to be a real, reachable conflict, not a benign gap:

`drain_mark_flight` is called unconditionally every poll (`body.py:7682`, no mode or `ai_mode`
gate) for as long as `mark_flight_goal` is non-`None`. Nothing clears that field on entering
`HVR`/`HVRT`, nor does `hvrt_translate` itself (confirmed by reading `_ai_pilot_hvrt_ready` and
`hvrt_translate`/`hvrt_hold`/`hvrt_step` — none touch `mark_flight_goal`), and
`AiPilotWheelGoal`'s own docstring already states `active_param` and `hvrt_direction` **can be
simultaneously set** — a standing heading goal and an HVRT translate are not mutually exclusive by
construction, mode 2's prior "can't happen" assumption was reviewed-fixed away for exactly this
reason. So a standing "fly to mark N" can still be live while the aircraft is hovering and
translating. When `decide_mark_flight` next decides to re-issue a heading past the deadband (the
realistic trigger: a hover-and-translate close to a mark is the bearing-sensitivity worst case —
tiny lateral drift swings the bearing by tens of degrees), `_drive_mark_flight_heading` writes
`ai_pilot_goal_transition`, which `_apply_ai_pilot_wheel_goal` applies through `set_parked_
heading` → `request_goal`. `request_goal`'s own docstring states its rule plainly: "speaking any
new heading... goal clears an outstanding translate direction... a spoken flight goal always takes
the wheel back from an HVRT translate." The mark-flight driver's automatic re-issue is not a
spoken command, the pilot never asked for anything, but it is indistinguishable from one to this
arbitration logic — so the hover slide silently ends, with no voice command, no readback, nothing
the pilot did to explain it.

Reproduced directly (not just traced): built a `CrewConsole` in mode 2, parked and in `"HVRT"`,
called `hvrt_translate("left")` and applied it (`hvrt_direction == "left"` confirmed on the
resulting `AiPilotWheelGoal`); set a live `mark_flight_goal` with the ownship 2000 m from the mark
(past `MARK_FLIGHT_CPA_THRESHOLD_M`, no `last_issued_heading_deg` yet so the first-poll re-issue
fires unconditionally); called `drain_mark_flight`, then `_apply_ai_pilot_wheel_goal` exactly as
`body.py`'s poll loop would. Result: `hvrt_direction` is `None` after the second apply — the
translate is gone, the exact CBTM-break pattern this round already fixed, now on the HVRT channel.

This is a **required fix**, not optional, for the same reasons Required Fix 1 was: E10's own
"any new heading or turn command... ends the flight to the mark" says the mark-flight side should
yield to a deliberate player action, not silently override it, and root `CLAUDE.md`'s "sane values,
always" ordering (aircraft limits/controllability, then a protective need, then the routine
profile) puts a player's own close-in hover inspection above the routine "fly to mark" goal that
got him there. The fix belongs in the same shape as Required Fix 1: clear `mark_flight_goal` in
`hvrt_translate`/`hvrt_hold`/`hvrt_step` (or, if the main loop judges `hvrt_hold`/`hvrt_step` lower
risk the same way `cbtm_align`/`cbtm_align_for_launch` were judged not required, say so explicitly
for each — but `hvrt_translate` itself must clear it, since that is the one that actually starts
the condition this fight depends on).

### Review Confidence

Full read for the port-fidelity portion (unchanged from the original review); this fix-round pass
re-read every changed line in `crew_console.py` around the four fixed sites, re-ran the
implementer's mutation proof independently, and traced + reproduced the HVRT conflict directly
rather than only reading the implementer's note about it. Did not re-read `mark_flight.py`,
`body.py`'s unrelated slices, or the test files beyond `test_fly_to_mark.py`, since nothing in the
fix round touched them — consistent with the original review's own "port fidelity: confirmed"
finding, re-verified via the merge-contents check above rather than a second full pass.

### Verdict (fix-round)

REQUIRED FIXES — the four-site clear (Required Fix 1) is correctly done and verified; the HVRT
translate/hold/step gap is a new required fix, found during this pass, not yet addressed.

### Fix-round 2 review

Video game add-on context: Petrobrain is a hobby add-on for the DCS World flight-simulation video
game; "fly to mark" steers the simulated co-pilot's game aircraft toward a numbered map point,
nothing here touches real hardware.

Reviewed the fix round addressed in commit `4420c333`, logged in `plans/use-marks/
implementation-fly.md` "Review-fix round 2" — the HVRT translate/hold/step gap this role's own
previous pass found and required a fix for. Main-loop decision stated in the implementation note:
every hover command ends fly-to-mark, each clear placed after that command's own readiness check.

**The three sites, all correct.** `hvrt_translate` (`crew_console.py:5624`), `hvrt_hold`
(`:5650` and `:5655`, both success paths — the "cancel an outstanding translate" early return and
the ordinary ready-gated branch), and `hvrt_step` (`:5671`) each carry `self.mark_flight_goal =
None` placed after `_ai_pilot_hvrt_ready()`'s own gate (or, for `hvrt_hold`'s cancel path, after
the "is a translate already outstanding" check), never before it — a refused `"NOT_READY"` call
clears nothing it did nothing to, exactly as the implementation note states. Each carries a
docstring line naming the review fix and citing the "every hover command ends fly-to-mark"
decision.

**Per-site tests — read, all three present and correctly shaped.**
`test_hvrt_translate_clears_it`, `test_hvrt_hold_clears_it`, `test_hvrt_step_clears_it`
(`test_fly_to_mark.py:213,227,239`) each set `ai_mode` to a value the readiness gate accepts
(`"HVR"` for translate/step, `"HVRT"` for hold), plant a live `MarkFlightGoal`, call the method,
assert `result["ok"] is True` and `mark_flight_goal is None`. `test_hvrt_hold_clears_it` only
exercises the ordinary ready-gated branch, not the "cancel an outstanding translate" early
return — a narrower gap than a missing test, since both paths are identical one-liners and the
mutation proof below covers the one it does exercise; worth noting, not required.

**End-to-end test through the real poll path — confirmed, and it is the real path.**
`TestHvrtTranslateEndsMarkFlight.test_translate_survives_a_standing_fly_to_mark`
(`test_fly_to_mark.py:297`) builds a real `ConsolePerceptionRunner`, calls `hvrt_translate("left")`
on a `CrewConsole` sharing its `parked_flight_state`, applies through the real
`body._apply_ai_pilot_wheel_goal`, then calls the real `drain_mark_flight` (now a true no-op since
the goal is already gone) and applies a second time — `hvrt_direction` is still `"left"` after
both applies. This is the reviewer's own reproduction from the previous round, now passing, through
the actual production call chain (`ConsolePerceptionRunner`/`_apply_ai_pilot_wheel_goal`), not a
restatement of the pure-method test above it.

**Mutation proof — reproduced independently, not trusted from the note.** Removed
`hvrt_translate`'s own clear line; `test_hvrt_translate_clears_it` and
`test_translate_survives_a_standing_fly_to_mark` both failed for the stated reason
(`MarkFlightGoal(mark_index=6, ...)` still live where `None` was asserted); restored the line;
`shasum` of `crew_console.py` matched pre-mutation exactly
(`4132bc4447a8902f1df38b93dc5742d9148ad180`); all 24 tests in `test_fly_to_mark.py` pass by name in
unfiltered `-v` output.

**Traced every remaining heading-goal writer, not just the file list.** Mapped all 33 write sites
of `ai_pilot_goal_transition`/`flight_control_goal_transition`/`ai_pilot_cbtm_transition`/
`ai_pilot_hvrt_transition`/`ai_pilot_hvrt_step_transition`/`ai_pilot_level_flight_transition` in
`crew_console.py` to their enclosing methods and cross-checked against all 18 `mark_flight_goal =
None` clear sites in that file plus the one in `body.py`'s forced-handover branch (19 total,
matching 10 original + 4 Required-Fix-1 + 4 this round's lines across 3 methods + 1 forced-
handover). Confirmed every heading/turn-writing method now clears it: `level_flight`,
`set_heading`, `increment_ai_heading`, `level_off`, `release_controls`,
`axes_turn_continuous`/`axes_increment_heading`/`axes_set_heading`/`axes_level_off`/
`axes_level_flight` (original ten), `cbtm_break`/`cbtm_break_away`/`axes_break_turn`/
`axes_break_away` (Required Fix 1), `hvrt_translate`/`hvrt_hold`/`hvrt_step` (this round). The
writers that still do not clear it are the ones already judged not to need it and nothing new:
`cbtm_align`/`cbtm_align_for_launch` (no competing heading write, named not-required in the
original review) and every `set_speed*`/`*_altitude*` writer (writes a different field of the same
`AiPilotGoalRequest`/`FlightControlGoalRequest`, never `heading_deg`/`turn`, consistent with E10
naming only "heading or turn"). No unguarded heading/turn writer remains.

**Checks** (independent run, this pass): `ruff format --check src tests` — 257 files already
formatted. `ruff check src tests` — all checks passed. `cd body-layer && .venv/bin/mypy src` —
no issues found in 104 source files. `.claude/scripts/fast-tests.sh body-layer` — 3025 passed, 4
xfailed, no failures (the prior round's flaky `test_mission_reading_client.py` timing test did not
recur this run). Targeted run of `test_fly_to_mark.py`/`test_mark_flight.py`/
`test_rules_mark_action.py`/`test_rules_flight_actions.py` — 122 passed.

### Review Confidence (fix-round 2)

Full read of the three new clear sites, their docstrings, all six new/changed tests, and the
end-to-end test's call chain. Re-ran the mutation proof independently rather than trusting the
account in the implementation note. Traced every write site of the six transition fields by hand
rather than sampling the ones the implementation note named. Did not re-read `mark_flight.py`,
`body.py`'s unrelated slices, or the port-fidelity material already confirmed in the original
review — nothing in this round touched them.

### Verdict (fix-round 2)

APPROVED
