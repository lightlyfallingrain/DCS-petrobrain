---
name: bl20-cbtm-break-leaves-mark-flight-goal-set
description: cbtm_break/cbtm_break_away/axes_break_turn/axes_break_away write a competing heading goal but never clear mark_flight_goal, so a standing "fly to mark" can re-fight a combat break one poll later
metadata:
  type: project
---

Found reviewing `feature/bl20-fly-to-mark`'s port of `[[BL-20]]` Stage 6 ("fly to mark N").
`cbtm_break`/`cbtm_break_away` (mode 2) and `axes_break_turn`/`axes_break_away` (mode 1) in
`body-layer/src/belief/crew_console.py` all write a heading goal through the same transition
fields (`ai_pilot_goal_transition`/`flight_control_goal_transition`) that `_drive_mark_flight_
heading` writes, but none of the four clears `mark_flight_goal` first — unlike the ten other
heading/turn/level-off methods, which all do (the plan's own Co-moving Fields table). Mode 2's
F-P7 "a break always wins" logic in `decide_ai_pilot_wheel` drops the *AiPilotWheelGoal* a break
interrupts, but never touches `CrewConsole.mark_flight_goal`, a separate field. Net effect: fly to
mark N, then a CBTM break is commanded (a real combat evasive maneuver) — the break's own heading
goal lands this poll, but the next poll's `drain_mark_flight` sees the bearing has drifted well
past `MARK_FLIGHT_HEADING_DEADBAND_DEG` (a break is a 90-180° change) and re-issues a heading back
toward the mark, overwriting the break. Flagged as Required Fix 1 in `plans/use-marks/review-
fly.md`, not fixed by this review — the fix is a one-line `self.mark_flight_goal = None` in each
of the four methods, same pattern as the other ten clear sites.

**Why this was missed by the plan, alignment, and the original Stage-6 review on
`feature/bl20-use-marks`**: `cbtm_break`/`axes_break_turn` predate `[[BL-20]]` entirely (commits
`29653f3b`/`5fe44225`), so the Co-moving Fields table — built by reading the heading/turn *rule
names* the plan itself introduces (`turn_heading_relative`, `turn_heading`, `level_off`,
`level_flight`, `turn_continuous`) — never considered a *pre-existing* action that writes the same
shared transition field under a different name family ("cbtm_*"/"axes_break_*" rather than
"turn_*"/"heading_*"). The table was complete against its own stated rule list and still missed a
real conflict.

**How this was found**: not by reading the plan's table and trusting its count, but by grepping
every write site of `ai_pilot_goal_transition`/`flight_control_goal_transition`/`ai_pilot_cbtm_
transition` directly in `crew_console.py` and checking each one against the clear-site list — the
standing "verify by grep, not by the account of it" habit
([[feedback_comoving_table_scope_is_participation_not_mere_membership]],
[[project_bl16_comoving_table_rising_edge_still_missed]]). **Lesson for next time: when a Co-moving
Fields table is built from "every rule that sets field X," also grep every *other* writer of field
X that the rule list did not name — a shared transition field can have writers from an earlier
feature that the new plan's own rule-name-driven table construction cannot see.**
