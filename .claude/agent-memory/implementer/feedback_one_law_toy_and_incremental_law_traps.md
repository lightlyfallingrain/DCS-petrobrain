---
name: one-law-toy-and-incremental-law-traps
description: BL-B154 one flight law (DCS video game add-on) -- traps met building flight_law_one.lua and its toy plant: an expected movement added to a lagged cockpit base is lost next step, a toy actuator integrated with h > tau explodes, a release reason not in flight_desired's derive_cause list goes silent, and the generator formula overshoots
metadata:
  type: feedback
---

Four things that cost time on BL-B154 Stage 1 (2026-12-05), each invisible from the plan text:

1. **Incremental law, lagged base.** `u_cmd = u_hat + delta` with `u_hat` the boxed, lag-shifted cockpit reading is
   idempotent for the solve (it re-asks while the error persists) but **drops anything added once** (an expected
   stick movement): next step the base has not moved yet. Keep such movements on top of the reading for the
   written-to-cockpit lag plus the lag steps (`exp_hist`). Pedals, not solved at speed, are simpler as previous
   command + movement.
2. **Toy actuator stability.** A first-order actuator stepped as `x += (target - x) / tau * h` explodes when the
   substep `h` exceeds `tau`; use `k = min(1, h / tau)`. A divergence of 1e5 deg in a bench run was this, not the law.
   Check the toy against a stable plant (growth 0) before believing a divergence.
3. **Hand-back reasons.** `flight_control.release_take(reason)` reaches body-layer's urgent line only through
   `flight_desired.lua`'s `derive_cause` pass-through list; anything else reads as the silent `release`. Body-layer
   itself needs no row. Grep `derive_cause` before adding a release reason.
4. **The plan's reference generator** (`sqrt(2 a e)` braking, `a` following at a jerk bound, `T_a` lag) overshoots
   and in a break does not settle; run `advance_reference` alone before reading closed-loop heading results.

**Why:** each looked like a law defect or a passing test for the wrong reason until isolated.
**How to apply:** for any further one-law stage or toy change, re-run the scratch isolation (stable plant, generator
alone) before attributing a bench failure; and remember a bench case that fails goes to the user untuned.
See [[feedback_scratch_variant_of_the_law_not_the_working_file]], [[feedback_nan_and_inf_take_different_paths_in_the_law]].
