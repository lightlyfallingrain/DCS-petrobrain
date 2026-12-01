---
name: cap-change-can-silence-a-downstream-limit
description: BL-16 law: lowering a profile cap that bounds a signal's rate can make a downstream limit on that same signal inert (U47's speed_accel_cap 1.4 silenced U36's 1.5 nose-up jerk); diff shipped-vs-off for every downstream limiter
metadata:
  type: feedback
---

A change to one rate/accel cap in `flight_profile.lua` can leave a *separate*, user-decided limit
on a downstream signal with nothing left to do. Nothing goes red. The tests for that limit run on
a hand profile or with a sub-threshold value. For example, U36's off-switch test deliberately uses
0.3, so it keeps passing.

Worked case, 2026-12-01 s14 fix 2: U47 lowered `speed_accel_cap_mps2` 1.9 → 1.4. That clamps
`a_ref_v`, the rate `dv_ref` changes. The U36 nose-up ramp (`goal_jerk_nose_up_mps3` 1.5) limits
how fast `a_f_goal_s` follows `dv_ref`. At 1.4 < 1.5 the U36 limit never binds. A probe showed
the shipped profile bit-identical to U36 off at both wire values. The implementer's log and the
profile comment both still said it binds.

**Why:** reviews check that the changed constant does what the plan says. Nobody asks which
*other* limiters sat downstream of the signal it bounds.

**How to apply:** when a review changes a cap or rate in the law, list every limiter applied
later to the same signal. For each, run the shipped profile against that limiter at its off value
(a toy-plant probe, about 20 lines). Identical output means the limiter is now inert, which is a
finding for the user even when the behaviour got better. Related: [[shared-profile-fixture-outlives-the-values-it-tests]].
