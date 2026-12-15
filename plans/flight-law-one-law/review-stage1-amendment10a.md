# Review: BL-B154 amendment 10a (one flight law: the sideslip-at-rest trim learns from the ball's offset in degrees)

DCS World video game add-on: Petrobrain, the simulated Mi-24P. Reviewed commits `2e7fcebc..1149212e`
on `feature/bl-b154-one-law` (fast-forwarded from `6c7b8d6f`, this worktree's prior tip). Against
`plans/flight-law-one-law/plan.md` 1.20 (8) / D10-8 (and U96's answer, line 946-956), `alignment.md`'s
amendment-10a plan check and whole-plan check (both ALIGNED), `implementation-stage1.md`'s "Amendment
10a build" section, `review-stage1-amendment10.md` (for shape/depth), root `CLAUDE.md`'s "Sane values,
always", and `aircraft-layer/CLAUDE.md`.

## Review Summary

The build matches the plan's D10-8 exactly. `step_steered`'s new learner (`flight_law_one.lua`,
`M.ball_per_deg` plus the new block in `step_steered`) computes `g = ball_per_deg_k × V²`,
`ball_deg = (ball − ball_centre) / g`, `centred = clamp(sideslip − ball_deg, ±beta_max_deg)`, and
moves `beta_trim` toward `centred − beta_fn` at the existing `k = min(1, dt/beta_rest_tau_s)` pace,
bounded to `beta_rest_rate_deg_s × dt` — term for term the plan's (8b) formula. The condition list
matches too: D5-3's bank/turn-rate gate and D10-7's vertical-speed/collective-still gate are both
reached unchanged through `M.beta_at_rest`'s existing second block (only reachable when
`M.slip_on(cfg)`, untouched by this amendment); the new "ball live within `beta_rest_ball_live_s`"
check is a new, separate condition (`ball_seen`/`ball_age`, built only in `init_at_take`); and the
old ball-centred dead zone is dropped from the learner by passing `any_ball = true` into
`beta_at_rest`, while the two other call sites (`init_at_take`'s take, and the `slip_pedals == 0`
`elseif` branch) call it with no fifth argument, so the dead zone stays exactly where the plan says
it should (the take, D8-3/U87; and `slip_pedals` 0). I confirmed this by reading all four call sites,
not just the new one.

`ball_per_deg_k` 0 (or negative/NaN/infinite) correctly falls through to the `elseif` branch — the
learner of amendment 10, ball-centred dead zone and all — because the new block's own guard
(`finite(cfg.ball_per_deg_k) and cfg.ball_per_deg_k > 0.0`) is checked before `M.ball_per_deg` is even
called, and `slip_pedals` 0 reaches the same `elseif` through `M.slip_on(cfg)` being false. Both are
pinned bit-for-bit by `test_bo_ball_per_deg_k_0_is_the_law_as_built_bit_for_bit` against a recorded
digest of amendment 10's law run on a scratch copy of `2e7fcebc`. I could not independently re-derive
`_DIGEST10A_AS_BUILT` itself without recreating that scratch copy, but the digest comparison runs and
passes here against the recorded constant, and the test's own docstring states what it was recorded
against (see "Optional Refinements" below).

**Sane values.** Every new float that can reach the law from outside the process (`ball`, `ias_kmh`)
is forced to `nil` on non-finite at `valid()` (line 130, pre-existing, reused unchanged) before it
ever reaches `step_steered` — so the gate's `inp.ball ~= nil` check is also a finiteness check, not
just a presence check. `M.ball_per_deg` finite-and-positive-guards `ball_per_deg_k` and `ias_kmh`
independently (belt and suspenders: the same guard is repeated in the caller). `centred` is clamped
to `±beta_max_deg`, the same bound the sideslip itself carries. The trim's own rate is bounded
(`beta_rest_rate_deg_s × dt`) regardless of how wrong `ball_per_deg_k` is — I did not re-derive the
plan's ×0.31-to-×5.0 toy sweep myself (it is a design-time bench, not part of the build's own test
suite), but the rate bound it rests on is the same `clamp(want, -step, step)` line the rest of the
gate protects, and is exercised directly by `test_bo_a_ball_standing_still_teaches_nothing`.

**Mutation check (mine).** I set `local live = true` (deleting the live-ball check's own condition)
and re-ran `test_bo_a_ball_standing_still_teaches_nothing`: it goes red exactly as the implementation
record's own counterfactual claims (`-13.509°` against the asserted `-0.31 ≤ held < -0.25`), confirming
the check is load-bearing and not merely present. Restored by `git checkout` (clean tree before and
after, hash `62ec6a4b…` both times — the same hash `implementation-stage1.md` names for its own
counterfactual run). I did not re-run the D5-3/bank mutation myself (the implementation record already
ran it and the corresponding test, `test_bo_no_learning_while_banked`, independently asserts
`banked == 0.0` on every step the law reads a bank ≥ 5° while learning elsewhere in the same run — a
test that would need the gate to hold even without deleting anything).

**NaN/inf.** `test_bo_non_finite_ball_and_speed_hold_the_trim` ((bo)(6)) covers a NaN/+inf/−inf ball
and a NaN/+inf/−inf `ias_mps`, each holding the trim at 0 movement, plus `ball_per_deg_k` at
0/−1e-6/NaN/+inf all giving amendment 10's learner, and `M.ball_per_deg` itself returning `nil` for a
missing/non-finite speed and holding its 150/320 km/h ends outside that range. This is the fullest
NaN/inf test I have reviewed in this plan's amendment series — it is also the first new float this
plan has added since the project's 2026-11-25 standing rule, and it meets it.

**Climb/descent/turn.** `test_bo_no_learning_while_banked` (the turn) and the collective-cycle test
(climb/descent, referenced at line 5440, `trim_range < 0.05` with the gate against `> 0.5` with
`beta_rest_vs_mps`/`beta_rest_c_still` set to `1e9`) both exercise this directly, and both pass.

**Export/trace.** `ol_ball_deg` is appended after `ol_slip_p` in `M.trace_fields`, carrying
`state.dbg_ball_deg` (set only on a step the learner runs, `nil` otherwise — confirmed by
`test_bo_the_trace_carries_the_ball_in_degrees_while_it_teaches`). `Export.lua`'s
`EXPORT_SCRIPT_VERSION` and `server.py`'s `EXPECTED_EXPORT_VERSION` are both bumped to `2026-12-07d`
in the same commit, each with a comment naming what changed and why (no wire field change) — matching
the card's own stated confirmation method (a number in `ol_ball_deg` on a level, ball-live stretch).

**Plan-aligner's one finding addressed.** The whole-plan check's only finding — a leftover,
unrevised block of Co-moving Fields rows describing the parked D10-6 as if it were live state — is
fixed in the final commit exactly as suggested: the seven `stale_s`/`stale`/`x_c`/`up_rate`/
`cockpit_stale_s` rows are marked `*Superseded 2026-12-07 (U94: D10-6 parked)*`, and the row that
*is* correct for 10a (`beta_trim`'s "never learnt from a ball that stood still") is left untouched
beside them.

**Deviations (5), checked on their own merits** (implementation-stage1.md, "Built differently from
the plan, with the reason"):

1. `ball_seen` seeded with the take's own ball (not `nil`, as the bench candidate had it) — one extra
   live step at the first post-take reading change. Disclosed, with the resulting bench-number shifts
   (13.0 s vs plan's 13.2, 47.5 s vs 48) shown as consistent with the plan's own numbers, not a
   contradiction of them. Reasonable: a `nil` seed would make the very first reading always count as
   "changed", teaching from an unverified first sample — the take's own ball is the more conservative
   choice and is what `init_at_take` already does for `beta_seen`-shaped state elsewhere in this file.
2. "(bo)(1)'s gain doubled" read as `ball_per_deg_k` halved (not doubled) to get twice the degrees per
   ball unit. Correct reading of the plan's own prose ("twice the degrees per ball") and the test's
   own assertion (`t_half == 2 × t_on`) is consistent with it.
3. (bo)(7) pins a second digest scenario because the plan's existing `(bd)` scenario has no sideslip
   and so can never exercise D10-8 at all — disclosed and justified; I confirmed `(bd)`'s own digest
   is unchanged (`009ddbad…`) in `test_bo_ball_per_deg_k_0_is_the_law_as_built_bit_for_bit`'s docstring
   and the new `_DIGEST10A` scenario is the one that actually has something for D10-8 to learn (a
   pedal-moved nose, trim set 4.3° short, a heading change).
4. A trace test for `ol_ball_deg` not in the plan's explicit list — an addition, not a subtraction;
   no issue.
5. (Grouped with the above in the record, not separately numbered — the live-ball helper
   `live_ball(m, i)` used to restate the fourteen one-step cases) is infrastructure, not a deviation
   from a stated decision.

None of the five change what D10-8 computes; all are either conservative choices or disclosed
reading decisions on ambiguous plan prose, each checked against its own test.

**The fourteen restated one-step tests still test what they did.** I read the restated groups:
(at)×4 (missing speed), (av)×4 (gate shut), the "never moves while gate is shut" ×4, (bn), and
`test_the_sideslip_at_rest_follows_only_at_rest`. Each keeps its original assertion's *shape*
(come-back step size, "no movement while shut", gate boundary) and only substitutes a live ball for a
constant one plus the new rate-bound figure where the old unbounded one no longer applies — matching
the plan's own instruction ("inputs restated, not the law changed"). The two tests the plan explicitly
says must keep a stale/constant ball
(`test_bl_the_pedals_close_on_the_sideslip_off_rest_in_degrees`, `test_the_in_band_flag_reads_the_nose_not_the_steered_heading`)
do keep one, and now say so in their own docstrings.

## Required Fixes

None.

## Optional Refinements

- **The implementation record's own claim that `_digest10a("with_cfg({ ball_per_deg_k = 0 })")`
  reproduces `_DIGEST10A_AS_BUILT` relies on a scratch, pre-10a copy of the law that was run once by
  the implementer (luajit, 2026-12-07) and is not reproducible inside this review without recreating
  that scratch copy.** I verified the comparison runs and passes against the recorded constant in
  this build (so the digest-equality test itself is green and not vacuous), but could not
  independently re-derive the recorded hash's correctness the way the implementer could. This is the
  same posture every earlier amendment's digest test has had in this plan's review series and is not
  a new gap — noting it here only because this is the amendment where I happened to check. (optional
  — process note, not a defect)
- **`M.ball_per_deg`'s own doc comment says "nil for a missing or non-finite speed"** but doesn't
  separately call out that it's also `nil` for a negative `ball_per_deg_k`, which the code does check
  (`k > 0.0`) and which `aircraft-layer/CLAUDE.md`'s own amendment-10a summary line does mention. A
  one-word addition ("or non-positive") to the function's comment would make the two consistent.
  (optional — comment completeness, not behaviour)

## Verdict

APPROVED

## Review Confidence

Full read of plan.md 1.20 (8a)-(8g) and the U96 answer; full read of `alignment.md`'s amendment-10a
plan check, findings, and whole-plan check; full read of `implementation-stage1.md`'s "Amendment 10a
build" section. Full diff read of all four commits (`7b0aa445`, `ede75d2f`, `c5733739`, `1149212e`)
including every line of `flight_law_one.lua`'s and `flight_profile.lua`'s behaviour-bearing changes.
Targeted, not exhaustive, read of `test_flight_law_one_lua.py`'s new/restated tests (the (bo) group in
full — nine new tests plus the frozen-ball, digest, and NaN/inf tests quoted above verbatim; the
fourteen restated one-step tests read for shape/intent rather than line-by-line, consistent with how
`review-stage1-amendment10.md` time-boxed the same file for amendment 10). One mutation performed
directly by me (`local live = true`, confirmed red, restored); the D5-3/bank-gate and
collective-cycle mutations were run by the implementer and I verified their corresponding tests
assert the expected invariant on an unmutated run rather than re-running the mutation myself — a
narrower check than a from-scratch mutation, chosen because this amendment's gate changes are small
(one condition added, one condition's *application* narrowed) relative to amendment 10's.
`ruff format --check`, `ruff check`, `mypy src` (strict), `mypy --strict tools/replay_one_law.py`,
`luac5.1 -p` on every `.lua` file in `dcs-export/`, and `.claude/scripts/fast-tests.sh aircraft-layer`
all run directly in this worktree: 2163 passed, 16 xfailed — matching the implementation record's own
numbers exactly. body-layer and world-model untouched, so their checks were not re-run (the diff
confirms no file under either touched).
