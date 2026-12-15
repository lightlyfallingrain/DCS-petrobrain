---
name: one-law-single-step-tests-see-the-moved-plan
description: BL-B154 one flight law (DCS video game add-on) -- a one-step `update` test reads the wanted acceleration AFTER `advance_reference` moved the plan (a += j_max*dt, x += v*dt), so "held climb" and "no height term" expectations built from the pre-step plan are off by small, real amounts; and the plan's generator alone reaches the 2 m band ~0.5 s later than an aircraft flying it
metadata:
  type: feedback
---

Met building amendment 6 (2026-12-05/06), each cost a red run that looked like a law defect:

1. **The wanted upward acceleration in a step is formed from the plan after it moved.** `step_references` calls
   `advance_reference` first, then `step_wanted` reads `ref_h.a` and `ref_h.v`. A test that sets
   `st.ref_h = {x, v, a = 0}` and expects `k_vs_error * v` gets `+ j_max*dt` (0.042 at 200 km/h) and a slightly
   larger `v`. Expect `st.ref_h.a + k_vs_error * st.ref_h.v` read back from the returned state.
2. **A "held climb" on one step is not held** unless the measured height is where the plan will be after the step
   (`x + v*dt`): otherwise `k_alt_error * v * dt` appears (0.015 m/s^2 at 8 m/s). Run the step once to learn the
   new `ref_h.x`, then put the aircraft there.
3. **"Changed in a hold moves no control" is exact only for terms that multiply zero.** `lead_height_m` in a hold is
   exact (no gap: `dir` is 0); `lift_per_vs_scale` scales the hold's correction (~1e-7 m/s^2 on the toy), so the
   collective differs by ~1e-8. Assert a tolerance and say why, rather than loosening silently.
4. **The plan's generator alone is ~0.5 s slower to "inside 2 m" than the aircraft flying it** (20.0 s vs 19.5 s,
   100 m at 8 m/s): the plan's end is gentle, the aircraft passes by 0.3 m. A "plan drawn for the rate held"
   comparison must say which it is.

**Why:** each looked like a stray term or a law defect until the step order was read.
**How to apply:** for any one-law unit test on a reference-driven quantity, read the expectation off the returned
state, not the state you set. See [[one-law-toy-and-incremental-law-traps]].
