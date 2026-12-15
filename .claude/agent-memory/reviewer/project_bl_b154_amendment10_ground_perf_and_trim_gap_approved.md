---
name: bl-b154-amendment10-ground-perf-and-trim-gap-approved
description: BL-B154 amendment 10 (ground toward the performance end, pedals on the sideslip) reviewed APPROVED — the plan-aligner's two CONCERNS (D10-6 scheduling, U95's ceiling-naming) were both closed before the build landed, and the trim-teaches-nothing gap the implementer self-reported is a real, disclosed, non-blocking regression
metadata:
  type: project
---

DCS World video game add-on. BL-B154 (one flight law), amendment 10, commits `c013d6ff..7d07d2ac` on
`feature/bl-b154-one-law`, reviewed 2026-12-07. Verdict: APPROVED, no required fixes.

**The plan-aligner's CONCERNS were already closed by the time the build happened, not left for the Reviewer
to re-raise.** Both of its findings (D10-6 built before the investigator pass its own Decisions text said it
"waits on"; U95's "no fixed 12 m/s top" answer not carried into Diagram 12/values table/tests/Risks) were
settled the same day by the user's own words and the main loop's follow-up commit, recorded in `alignment.md`'s
own closing note. Checked directly: `climb_sane_max_mps` 25 m/s is named a sane-values ceiling (never a
performance limit) everywhere I looked — profile comment, values table, test docstrings, implementation
record — and D10-6 is simply absent from the shipped code (no `ol_stale`, no stale-cockpit branch anywhere).
**Lesson confirmed again (same shape as amendment 9's U90/U91 gap):** before judging an amendment on a
plan-aligner CONCERNS verdict, check whether a later commit or the Decisions section's own "answered again"
note already closed it — `alignment.md`'s own "Main loop, after this check" paragraph is the fastest way to
find this, when it exists.

**A disclosed design gap, judged non-blocking correctly:** with `slip_pedals` on, D10-5 (pedals close on the
sideslip off rest, in degrees) and D10-7 (the ball teaches the trim in level flight) now fight over the same
variable — D10-5 holds the sideslip at the law's own belief about rest, so the ball never moves far enough
off-centre to teach anything new. Five strict `xfail`s ((ap)×3, (aq)×2) pin this with exact before/after
numbers; I reproduced them as-is (no mutation needed, they already fail red) and confirmed card 9's own go
criteria (row 2: ball offset "printed... not judged") never depend on the mechanism this breaks. The
implementer's own record names this for the architect rather than silently shipping it or quietly fixing it
in-amendment — the right call, and the right place to leave it (not a required fix here).

**What held up well on direct mutation, worth the same check next amendment with a new divide-prone
formula:** `M.ground_climb`'s finite guard on `points`/`g0`/`v` — removing it (restored after) turns
`test_bf_a_wall_meets_the_sane_ceiling_and_a_non_finite_input_the_routine_ends` red on all three of nan/inf/
-inf. The parametrized test itself already covers `0/0`, `1/0`, `-1/0` directly (not just "a bad value"), which
is the right shape for the project's standing isfinite rule.

**A "couplings (not guarded)" note that reads scarier than the code is:** the implementation record flags
`rho_d_table` (0.45) only staying inside `expect_share` (0.5) "for `rho_d_scale` under 1.11" — and
`rho_d_scale` is itself live-settable up to 2.0 via `debug_api.lua`. Looked like a real sane-values gap at
first read. It is not: `M.expected_pedal` clamps its result to `±expect_share × |d_c|` unconditionally, so a
live `rho_d_scale` above 1.11 only saturates the term early (a tuning/behaviour nuance) rather than letting
the pedal exceed its bound. **Lesson: when a "couplings (not guarded)" note names a ratio against an
in-flight-settable key, check whether the function's own return value is clamped downstream before treating
it as an unguarded sane-values risk** — the clamp, not the ratio, is often the real boundary.

Related: [[project_bl_b154_amendment9_ground_ahead_approved]] (same backpropagation-gap shape, one amendment
earlier), [[reference_reuse_test_harness_for_independent_digest_check]] (the bit-for-bit proof technique, now
confirmed a third time), [[project_bl_b154_stage1_bench_gate_stop_is_by_design]].
