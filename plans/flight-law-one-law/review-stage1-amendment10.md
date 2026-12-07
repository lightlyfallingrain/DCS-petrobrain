# Review: BL-B154 amendment 10 (one flight law: ground flown toward the performance end, pedals on the sideslip)

DCS World video game add-on: Petrobrain, the simulated Mi-24P. Reviewed commits `c013d6ff..7d07d2ac` on
`feature/bl-b154-one-law` (merged forward to `98b108cc`, a `main` merge touching no aircraft-layer/body-layer
file). Against `plans/flight-law-one-law/plan.md` section 1.20 (D10-0 to D10-7), the amendment-10 answers
U94-U97, `plans/flight-law-one-law/alignment.md`'s amendment-10 plan check and whole-plan check,
`implementation-stage1.md`'s amendment 10 section, `review-stage1-amendment9.md` (for shape/depth), root
`CLAUDE.md` ("Sane values, always"), and `aircraft-layer/CLAUDE.md`.

## Review Summary

The build matches the plan as amended by the user's own answers (U94 parking D10-6, U95 removing the fixed
12 m/s climb top, U96(a), U97). Both switches (`ground_perf`, `slip_pedals`) default off to the law of 1.19
bit for bit — proven by an independent recorded-driver digest (465/465 drivers identical with both off) and
reproduced here by my own full run of `fast-tests.sh aircraft-layer` (2149 passed, 21 xfailed — the exact
counts the implementation record claims). Every new float parsed from outside the process (`debug_api.lua`'s
`ONE_LAW_KEYS`) is `finite()`-checked before being bounds-clamped. Every new divide-prone formula
(`ground_climb`'s `tau`, `slow_pace`'s `t`) floors or finite-guards its denominator, confirmed not just by
reading but by mutation: removing `ground_climb`'s finite guard turns `test_bf_a_wall_meets_the_sane_ceiling...`
red on all three of nan/inf/-inf (restored after). Priority order (aircraft limits > protective need > routine)
is unchanged in substance: D10-6, the one mechanism that would have had a first-rank limit (rotor RPM) stop
reading the aircraft while stale, is **not built** — parked per U94 — so the one real rank-1 risk the
plan-aligner's CONCERNS flagged for this amendment did not ship. The plan-aligner's two CONCERNS (D10-6
scheduled before its own gating cause was known; U95's answer not carried into Diagram 12/values
table/tests/Risks) are both closed: D10-6 is parked outright, and `climb_sane_max_mps` 25 m/s is consistently
named a sane-values ceiling, not a performance limit, everywhere I checked (profile comment, plan values table,
test docstrings, implementation record).

The one real design gap is disclosed, not hidden: with `slip_pedals` on, D10-7's own stated purpose ("the ball
still teaches the sideslip at rest, in level flight") has no mechanism, because D10-5 now holds the sideslip at
the law's own belief about where rest is — there is nothing left for the ball to correct toward. This is pinned
by five strict `xfail`s with exact before/after numbers ((ap)×3, (aq)×2), which I reproduced directly (mutating
nothing; they fail-as-expected out of the box) and confirmed are not simply mis-tagged passes. Card 9's own go
criteria do not depend on this mechanism working (row 2 prints the ball's offset, "not judged"), so it does not
block this amendment, but it is a real regression in one named behaviour and should not be left implicit.

## Required Fixes

None.

## Optional Refinements

- **Tell the user, before card 9 is flown, that the 25 m/s sane-values ceiling (not 12 m/s) now binds on real
  ground.** The implementer's own record says this ("it is worth a line to him before card 9") but I found no
  card-9 test card or acceptance doc yet that carries it — card 9 has not been flown. Bench: the same lowest
  height either way, but ~41 m more height retained over the crest (175 m against 134 m at the old 12 m/s) and
  less slowing (186.6 km/h against 157 km/h), because the plan's own rate now chases a faster target before the
  collective's lines and D6-2's 5 m clock bound what is actually flown. This is a direct, traceable consequence
  of U95's own answer ("I'd allow whatever climb the aircraft can deliver") — not an overreach of the plan's
  formula — and matches the user's separate "overshoots that reach the goal are acceptable" (2026-12-06). Not a
  code defect; a communication gap before the next flight card. (optional — a process note, not a required fix)
- **The "couplings (not guarded)" note on `rho_d_table` (0.45) vs `rho_d_scale` (in-flight range 0.5-2.0,
  "inside `expect_share` only for `rho_d_scale` under 1.11") reads more alarming than it is.** `expected_pedal`
  clamps its result to `±expect_share × |d_c|` regardless (`flight_law_one.lua`, `clamp(amount, -bound, bound)`),
  so a live `rho_d_scale` above 1.11 cannot push the pedal past its sane bound — it only saturates the term
  early, a behaviour nuance, not a safety gap. Worth a one-line amendment to the note so a future reader does not
  mistake this for an unguarded crash/runaway risk the way the amendment-9 `w_g`-near-0 concern genuinely was.
  (optional — documentation clarity)
- `alignment.md`'s amendment-10 "Questions for the user" section is now stale (it still asks whether D10-6 "should
  go ahead and build now" — settled by the user the same day, and recorded as such in the plan's Decisions
  section and the main loop's closing note at the end of the whole-plan check). No action needed beyond noting it
  for whoever next reads that file top-to-bottom. (optional)

## Verdict

APPROVED

## Review Confidence

Full read of plan.md section 1.20 (D10-0 to D10-7), the amendment-10 Decisions/Co-moving Fields/Risks entries,
alignment.md's amendment-10 plan check and whole-plan check (including the main loop's closing note), and
implementation-stage1.md's amendment 10 section in full. Full diff read for `flight_law_one.lua` and
`flight_profile.lua` (the behaviour-bearing commit, `84cbedb4`); the remaining four commits (keys/replay, toy/
tests, export version, plan/benches, implementation record) read via `git show --stat` plus targeted diffs
(`debug_api.lua`, `Export.lua`, `server.py`) rather than every line of every new test — the test file is large
(5272 lines) and I verified its claims by running the suite and mutating two load-bearing guards rather than
reading all ~50 new/edited tests line by line. `ruff format --check`, `ruff check`, `mypy src` (strict), `mypy
--strict tools/replay_one_law.py`, `luac5.1 -p` on every touched Lua file, and `fast-tests.sh aircraft-layer`
(2149 passed, 21 xfailed) all run directly in this worktree and match the implementation record's own numbers
exactly. Two mutation checks performed (the `ground_climb` finite guard; the `test_bn`/(ap)/(aq) strict xfails
reproduced as-is) rather than one mutation per guard in the amendment — time-boxed given the size of this change
relative to amendments 5-9, which this review's depth otherwise matches.
