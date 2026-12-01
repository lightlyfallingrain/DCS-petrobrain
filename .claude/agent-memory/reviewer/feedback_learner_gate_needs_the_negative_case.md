---
name: learner-gate-needs-the-negative-case
description: An online learner (BL-16 pedal ceiling, write bias) tested only for "learns the thing" can still learn it when the thing is absent; run it against a plant WITHOUT the feature before approving, and trace what the learnt value gates downstream.
metadata:
  type: feedback
---

When a review covers a value learnt online (`fc_pedal_ceiling`, `fc_write_bias` in
`flight_control.lua`, or any EMA "belief"), run the learner against a plant that does **not**
have the feature it is meant to detect, and check the belief does not move.

**Why:** 2026-12-01 full-law review of BL-16 mode 1. `TestPedalCeilingLearner` proved a real
pin corrects a wrong seed, and several earlier reviews (this role's included) approved it. The
gate only asks "is the pedal near the believed ceiling and steady" and never "did the pedal fail
to follow its command". With a plant that has no stop, a pedal held steady at 0.64, 0.60, …
walked the belief 0.678 → 0.40. That belief gates a branch (`pedal_binding`) that lowers the
vertical demand and makes `h_ref` follow the aircraft down, at any speed, until 55 m AGL. In the
toy plant it reproduced the BL-B148 signature (500 → 300 descent ending near 50 m). The miss was
reading the test as "the learner works" when it only covers the positive half.

**How to apply:**
- For every learner: one test with the feature present (learns), one with it absent (does not).
  If the second is missing, write it as a probe before approving.
- Then grep what reads the learnt value and ask what a wrong belief does there. A belief that
  feeds a "controllability" or "protective" branch is rank-1 state, however small its learner.
- A branch whose own action holds the signal at the learner's gate threshold (the ease holds the
  pedal at `ceiling - margin`, the gate opens at `ceiling - margin`) can feed its own drift.
- Related: [[toy-plant-test-profile-must-match-shipped-values]] — the S12 plant still runs
  `max_accel_mps2` 1.0 against body-layer's 2.0.
