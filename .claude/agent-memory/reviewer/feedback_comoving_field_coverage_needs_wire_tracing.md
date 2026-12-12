---
name: feedback-comoving-field-coverage-needs-wire-tracing
description: A co-moving flag's clear-site audit must trace what each write actually reaches on the wire, not just which methods write the same Python field -- BL-20 fly-to-mark's HVRT gap was missed by the implementer's own file-and-grep sweep.
metadata:
  type: feedback
---

BL-20 ("fly to mark N", `plans/use-marks/`) Required Fix 1 asked for `mark_flight_goal` to be
cleared on every CBTM/axes break. The implementer fixed all four sites, then grepped every writer
of the mode-2/mode-1 one-shot transition fields against every `mark_flight_goal = None` site and
flagged `hvrt_translate`/`hvrt_hold`/`hvrt_step` as *not* clearing it -- but judged it low-risk and
did not fix it, reasoning "a HVRT translate is not itself a heading/turn command in E10's sense."

That reasoning stops at the Python field. Tracing one more hop -- what `mark_flight_goal`'s own
re-issue actually writes to, and what that write does downstream -- found a real fight:
`drain_mark_flight`'s automatic heading re-issue goes through the *same* `ai_pilot_goal_transition`
→ `_apply_ai_pilot_wheel_goal` → `set_parked_heading` → `request_goal` path a spoken heading
command would, and `request_goal`'s own docstring says plainly that *any* new heading clears an
outstanding HVRT translate direction. The mark-flight driver's automatic re-issue is
indistinguishable from a spoken command to that arbitration logic, so a standing fly-to-mark goal
silently ends a hover slide the first time the deadband is crossed -- no voice command, no
readback, nothing the pilot did to explain it. Reproduced directly (not just read): built a
console in mode 2/HVRT, started a translate, set a live `mark_flight_goal` 2000 m from a mark
(forces an unconditional first-poll re-issue), drained it, applied the transition -- `hvrt_direction`
came back `None`.

**Why this matters for future co-moving-field reviews**: a "which methods write the field this
flag competes with" grep (what the implementer did, and what Required Fix 1 itself asked for) finds
every *direct* writer but not a downstream channel the flag's own consumer routes through. The
real question is "what does this field's own effect (its re-issue, its driver, its write) actually
reach once it leaves this method" -- here that meant reading `request_goal`'s docstring, not just
grepping for `mark_flight_goal =`.

**How to apply**: when reviewing a required fix for a co-moving/standing-goal field that drives a
shared wire channel (anything going through `ai_pilot_goal_transition`/`flight_control_goal_
transition` or similar), don't stop at confirming the named sites clear the field. Trace the
*driver's own write* (here, `_drive_mark_flight_heading`) forward through whatever applies it
(`_apply_ai_pilot_wheel_goal`) to the end of that chain, and check whether anything else sharing
that channel has an arbitration rule the driver's automatic write would trip without meaning to.
A docstring stating an arbitration rule ("any new heading clears X") is exactly the kind of thing
grep for `mark_flight_goal` will never surface, because the rule lives on the *other* field's
write path, not this one's clear sites.

See [[project-bl20-cbtm-break-leaves-mark-flight-goal-set]] (original review miss this fix round
corrects) for the first half of this pattern.
