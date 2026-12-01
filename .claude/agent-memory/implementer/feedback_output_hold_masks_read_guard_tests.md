---
name: output-hold-masks-read-guard-tests
description: a write-stage non-finite hold makes a single shared test pass regardless of which upstream read guard is reverted -- test the read guard's own persistent-state consumer, not the final write
type: feedback
---

When a module has BOTH a per-field read guard (e.g. `flight_control.lua`'s `read_measured`,
`law_is_finite` on each telemetry field) AND a write-stage non-finite hold (`write_outputs`
holding the previous good value on a NaN target), a test that only asserts "no non-finite value
ever reaches the axis, mode stays active" (`test_a_non_finite_read_never_reaches_an_axis` in
`aircraft-layer/tests/test_flight_control_law_review_2026_12_01.py`) passes **regardless of which
upstream read guard is reverted** — the write-stage hold alone satisfies it. BL-16's review
(`plans/flight-lift-vector/review-2026-12-01-mode1-full-law.md`, R2) found 13 of 14 guards in
that file were untested this way: mutation-tested by reverting each guard and re-running the
whole 1560-test suite, only 8 of 22 mutations (across several findings) were caught.

**How to apply:** when a guard's job is "fail soft so a persistent integrator never gets
poisoned," test the integrator's own recovery, not the final write in isolation. The reliable
shape: corrupt the read for ~1s, restore it, then introduce a NEW, distinguishing input and
assert the axis **answers again** (moves materially from where it was frozen). If it doesn't
move, the integrator was poisoned and the output hold is masking it forever. See
`plans/flight-lift-vector/implementation-review-fixes-2026-12-01.md`, "## R2 — guard tests" for
the worked mutation table (one row per guard, mechanism, test, caught/not).

**Three traps found doing this, each cost real time:**

1. **A field consumed only via `measured.X_estimator or measured.X_raw` is usually dead** once
   the estimator primes (a few frames in). `p_deg_s`/`q_deg_s`/`r_deg_s` read fine from
   `read_measured` but are overridden by the LV-0 estimator's own `phi_dot_deg_s`/
   `theta_dot_deg_s`/`psi_dot_deg_s` almost immediately — their only LIVE consumer turned out to
   be the ONE-TIME take seed (`law_init_at_take`'s `t_p`/`t_r` fallback), read before the
   estimator primes. Corrupt the read AT THE TAKE FRAME, not during ongoing flight, and check the
   axis is never written at all (no previous good value exists yet to hold), rather than trying
   to show recovery mid-flight.
2. **A separate, weaker-guarded pipeline reading the SAME upstream value confounds the test.**
   `self_data.Heading` feeds both `read_measured`'s own `psi_deg` (properly `law_is_finite`-
   guarded, finding 7) and the LV-0 estimator's own Euler-rate/lambda computation (a type-only
   check, unrelated and unfixed). A sustained bad heading corrupts the estimator identically
   whether `read_measured`'s guard holds or not — the test is green/red for the wrong reason
   either way. Fix: corrupt for the take frame only, which isolates the ONE-TIME persistent seed
   from the ONGOING estimator confound.
3. **Not every guard has an observable consequence.** `pos_valid`/`pos_x`/`pos_z`'s only consumer
   (a terrain look-ahead "ahead" distance filter) rejects a point on both a NaN and a
   `math.huge` corrupted position regardless of the guard, because the distance comparison
   itself is false either way (NaN comparisons are always false; an infinite distance is never
   "ahead"). Verify with BOTH NaN and +-inf before concluding "no test" — don't stop after NaN
   alone fails to distinguish.

A test-mock profile table that's missing a field only crashes once some new test finally reaches
the code path that reads it — `protective_accel_cap_mps2`/`protective_w_cap_mps` were absent
from `test_flight_control_lua.py`'s `flight_profile.ACTIVE` mock for the whole BL-16 lift-vector
series because no existing scenario ever got `floor_binding`/`terrain_binding` to `true`. Add the
field with the real module's own value (check the sibling Python-level toy-plant file's own
profile first — it usually already has it).
