---
name: output-hold-masks-read-guards-in-finite-tests
description: BL-16 flight_control.lua -- once write_outputs holds a non-finite target, a test asserting "no non-finite axis write" passes with every read_measured finite-guard removed (16 of 17 guards undefended at cb8375b0); a defence-in-depth layer makes the layer above it untestable by the same assertion, so assert recovery (the axis answers again), and mutate per guard
metadata:
  type: project
---

When a fix adds two layers for one hazard (guards at the reads AND a hold at the output), a test
that asserts only the final symptom ("nothing non-finite is written, mode still active") is held
by the last layer alone. Each earlier guard can be deleted with the suite green.

**Why:** fix round `cb8375b0` for review finding 7 (`plans/flight-lift-vector/
review-2026-12-01-mode1-full-law.md`). The Implementer reported "8 of 9 read cases fail against
the pre-fix law", which was true and proved nothing per guard: pre-fix had neither layer.
Per-entry mutation at re-review: pitch, `w`, radar, AGL, TAS, heading, position, ASL, the three
angular rates, `bank_valid` and both RPM readers each reverted alone left 1560 tests green. With
the pitch guard removed the law state stays NaN and the pitch axis is frozen for the rest of the
take with `fc_mode` "active" -- the old defect, now silent.

**How to apply:** for any "falls soft on a bad read" guard in this module, the assertion that
defends it is behavioural recovery: restore the read, change the measured value, and assert the
axis moves (`test_the_pitch_axis_answers_again_after_a_nan_pitch_read` is the shape). And when an
Implementer's evidence is "N of M fail on the pre-fix law", ask which single change makes each one
fail. Related: [[fix-shape-needs-a-disturbance-and-wrong-input-probe]].
