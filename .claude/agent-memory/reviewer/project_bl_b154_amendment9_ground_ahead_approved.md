---
name: bl-b154-amendment9-ground-ahead-approved
description: BL-B154 amendment 9 (ground ahead / radar altitude, D9-1 to D9-7) reviewed APPROVED — the plan-aligner's U90/U91-backpropagation CONCERNS was closed by a dedicated commit before the law code was written, and the law code built from the corrected text matches it
metadata:
  type: project
---

DCS World video game add-on. BL-B154 (one flight law), amendment 9, commits `3e243591..2a5b59bc`
on `feature/bl-b154-one-law`, reviewed 2026-12-07. Verdict: APPROVED, no required fixes.

**What this confirms about the project's own backpropagation-gap pattern**
([[project_bl_b154_amendment9_u90u91_not_backpropagated]], the plan-aligner's memory on the same
amendment): the gap it found — the user's same-day 140 km/h answer (U90/U91) landing only in the
Decisions note, not in D9-6's formula, Diagram 11, the values lists, test (bb), the Co-moving row,
the Risks entry, or card 8's go rows — was closed cleanly by a dedicated commit (`b42f5906`,
"carry the 140 km/h answer through the plan") run *before* the implementer touched any Lua. Every
place the plan-aligner named was checked directly against that commit's diff and matches. The law
code built afterward (`flight_profile.lua`'s `speed_give_floor_kmh = 140`, the one law's own copy;
`flight_law_one.lua`'s `speed_for_ground`; test (bb)'s and the debug-API bounds' use of 140) is
consistent with the corrected text. **Lesson for next time a plan-aligner CONCERNS names a
backpropagation gap: check whether a later commit in the same amendment's range closed it before
judging the amendment on the stale text** — `git log <concerns-sha>..<tip>` for a commit whose
message says "carry the answer through" is the fast way to find it.

**What held up well, worth re-checking the same way next ground/terrain amendment:**
- `ground_ahead = 0` reproduces the pre-amendment law bit for bit, proven by an independent
  SHA-256 digest (`git show` on the pre-amendment commit, run through the *same* test harness as
  the new code, not derived from it) — the same "reuse the harness for an independent digest
  check" shape as [[reference_reuse_test_harness_for_independent_digest_check]], now confirmed a
  second time on this plan.
- Every new pure function (`track_points`, `ground_line`, `need_ahead`, `speed_allowed`,
  `speed_for_ground`) returns `nil`/unchanged-input on any non-finite operand at its own boundary,
  and the two division-prone formulas (`need_ahead`'s `tau`, `speed_allowed`'s `gamma`
  denominator) floor their denominator at `terrain_tau_min_s` — so "gamma with d near 0" (a named
  review-brief concern) cannot produce an unbounded ratio. Worth the same check — floor every
  denominator a point's distance feeds — on the next amendment that adds a geometry ratio.
- The new in-flight debug-API keys are checked with `finite()` *before* being clamped to their
  declared bounds (`debug_api.lua` line ~420), so a live-set NaN/inf cannot reach the law even
  though these are human-operator inputs, not just config.

**A real but disclosed deviation, judged acceptable:** D9-1's plan text names `psi_s − psi` as the
angle to turn the grid by; the build uses the measured sideslip (`inp.beta`) instead, because
`psi_s − psi` is `beta_off` (sideslip less sideslip *at rest*), near 0 at rest, and would not turn
the 7° at 150 km/h D9-1 exists to correct. The implementer's own deviation note gives this
reasoning and it checks out against the law's other sideslip handling — the right reading of the
design intent, not a misreading of the literal formula. Flagged as an optional refinement (the
plan's own formula text is still uncorrected) rather than a required fix, since the code is
correct and the deviation is disclosed, not hidden.

**A whole-plan-check claim that turned out wrong, also judged acceptable:** `alignment.md`'s
amendment-9 whole-plan check asserted test (bc) "pins ... so it cannot move a result that already
passed." Three cases did move (D9-7's own target cases — a plan reversing/starting against its
goal while sinking), recorded as three strict, well-explained `xfail`s with before/after numbers.
This is D9-7 working as designed on exactly the cases it targets, not a regression; the
implementation record's account is accurate even though `alignment.md`'s own prediction was not.
Flagged as optional (keep `alignment.md` itself current) rather than required, since nothing in
the shipped behaviour or test suite is wrong.

Related: [[project_bl_b154_amendment9_u90u91_not_backpropagated]] (the finding this review closed
out), [[project_bl_b154_whole_plan_self_audited]], [[project_bl_b154_stage1_bench_gate_stop_is_by_design]].
