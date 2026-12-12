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

### Review Confidence

Full read.
