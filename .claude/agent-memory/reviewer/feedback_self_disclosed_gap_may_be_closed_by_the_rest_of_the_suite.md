---
name: self-disclosed-gap-may-be-closed-by-the-rest-of-the-suite
description: When an implementer discloses a golden/regression test's own blind spot (named perturbations that produce zero diff), don't stop at reading whether other named tests "cover" it — reproduce the exact perturbation and run the FULL suite, since a gap in one test can already be closed by unrelated pre-existing tests that happen to call the same production entry point.
metadata:
  type: feedback
---

BL-B147 (split `law_update` into four Lua helpers): the implementer's own `implementation.md`
flagged, honestly, that two of three deliberate perturbations it tried while building the golden
test (`TestBlB147SplitIsBehaviourPreserving`) produced zero diff against the golden recording —
swapping `pedal_near_ceiling`/`pedal_capped_low_speed` at the `law_altitude_shaper` call site, and
swapping `a_ref_h`/`f_eff` at the `law_speed_shaper` call site — because the 450-frame scenario
never drives the pedal-ceiling speed-up paths. It asserted this was fine because "unit-level
coverage already exists (`TestPedalCeilingEase` et al., pre-existing, untouched by this split)."

Rather than accept that by reading the test names, I reproduced both perturbations directly against
the real `flight_control.lua` (per [[lua-named-mutations-are-cheap-to-reproduce-directly]]) and ran
the **full** `test_flight_control_law.py` suite, not just the golden test class. Both were caught:
the `a_ref_h`/`f_eff` swap failed 3 tests in `TestPedalCeilingSpeedUp`; the
`pedal_near_ceiling`/`pedal_capped_low_speed` swap failed 1 test in `TestPedalCeilingEase`. Both
caught *because* every one of those pre-existing tests calls the public, post-split
`flight_control.law_update(...)` directly — the split routes the real entry point through the new
helpers, so a pre-existing unit test that happened to be written before the split still exercises
the new call sites and catches an argument-order regression there, with no change to the test
itself.

**Why this matters as a general check, not just a BL-B147 one-off**: a disclosed gap in test A does
not mean the defect class is uncovered — it may already be covered by test B, C, D for a reason
unrelated to A (B/C/D call the same production function, not because anyone wired them to the
split). The only way to know is to make the actual edit and run the whole suite, not just the test
the implementer named.

**How to apply**: when an implementer's own report names a specific "this scenario doesn't
exercise X" gap and then claims other tests cover it, don't accept the claim from the test names
alone. Reproduce the exact named perturbation against the real source and run the full relevant
test file (or module), not just the one golden/regression test under discussion. If it's caught,
the claim is verified and no new test is required — record in the review that this was checked by
mutation, not by reading. If it's not caught, the disclosed gap is real and either needs a targeted
test or should be escalated as a required fix.
