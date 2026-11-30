---
name: symmetric-fix-wider-than-evidence
description: BL-16 flight_control.lua -- two locals (a_f_goal_s/a_u_goal_s) sharing an identical if-structure does not mean a fix belongs on both; check each against its own evidence before widening symmetrically.
metadata:
  type: feedback
---

In `flight_control.lua`'s `law_update`, `a_f_goal_s` (forward/speed channel) and `a_u_goal_s`
(vertical/altitude channel) share the exact same `if lambda >= 1.0 then ... else <ramp> end`
structure (a jerk limiter bypassed above `lambda_forward_kmh`). The sortie-11 pitch-step defect
was in `a_f_goal_s` only (confirmed: `theta_d` stepping on a SPEED command). I first "fixed" both
symmetrically since they look identical — this broke `TestEngineRpmGatedCollectiveSchedule`
(spooled-up vs spooled-down collective rates collapsed to equal, both now bounded by the new
ramp instead of each by its own engine-RPM cap), a materially wider behaviour change (every
commanded ALTITUDE step, not just speed steps) than the reported symptom justified.

**Why:** structural symmetry between two code paths is not evidence that both need the same fix.
The actual evidence (a trace, a reported symptom) names one specific channel; the other sibling
is a separate claim requiring its own evidence, even when the code "looks the same."

**How to apply:** when two locals/branches share an identical structure and only one is
implicated by the evidence, fix only that one first, run the full suite, and treat a fix to the
sibling as a second, separately-justified change — even if it feels incomplete or asymmetric to
leave the sibling alone. Document that the sibling was deliberately left (with the specific test
that caught the problem) so a later pass doesn't rediscover the same trap.

See `[[feedback_terrain_routine_overrides_braking]]` for a related lesson from the same debug
session (same branch, same file): verify the actual mechanism, not the superficially similar one.
