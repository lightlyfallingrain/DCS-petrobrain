---
name: degenerate-fixture-cancels-the-bug-by-construction
description: A "regression test" whose fixture values make the buggy formula's two halves cancel exactly, so it passes on both the buggy and fixed code -- caught only by mutating the fix, not by reading the test.
metadata:
  type: feedback
---

A regression test can read as exactly on-target (right call sites, right scenario shape, right
assertions) and still prove nothing, when its own numeric fixture happens to sit on the exact
point where the buggy formula's two terms cancel.

**Worked example (BL-16 lift-vector law, fix round 2026-11-29, `review-2026-11-29-r2.md`).** The
prior review's required fix 2 asked for a regression test proving flat terrain + an altitude-goal
step/sink produces no spurious terrain demand (defect 1: the gate's `c` term and `goal_asl`'s
`alt_goal_agl` term were supposed to cancel for a *correct* AGL goal, leaving a pure
terrain-elevation test). The implementer's new test used `terrain=[(300,0.0),(600,0.0),(900,0.0)]`
with `h_m=asl_m=100.0` -- every look-ahead point's ground height set to **exactly** the current
ground elevation. Traced by hand: for an AGL goal, `c` and `alt_goal_agl` are literally the same
value, so the gate (`t + c > goal_asl`) reduces to `0.0 > 0.0` -- false, by construction, on the
pre-fix code *and* the post-fix code alike, regardless of any goal step or sink (neither term
depends on them). Reverting `flight_control.lua` to the pre-batch commit and re-running the test
left it green. The actual bug is real and the fix is correct -- a 0.5 m terrain irregularity (still
"flat" in every practical sense) made the pre-fix code's demand jump to 9.71 m/s against a sane
−3.04 m/s post-fix, for the identical goal step. The test's fixture, not the Lua fix, was wrong.

**Why reading the test did not catch this.** The test's docstring, scenario shape, and assertions
all matched the plan's own required-fix wording exactly -- it read as "the gate's own call site,
exercised." The flaw was a numeric identity invisible without deriving the formula by hand or
running it: `t == ground_asl` exactly is the one input that makes the gate trivially false under
*any* version of the code, because the two sides of the subtraction the fix is about are
structurally equal there.

**How to apply.** When a regression test's fixture sits at a round, "clean" number (zero,
exact equality between two independently-computed quantities, a boundary value), treat that as a
flag, not a convenience -- a clean number is exactly where a cancelling identity hides. Mutate
first: revert the fix (checkout the pre-fix commit for the touched module, or hand-edit the gate
back) and re-run the specific new test before trusting it. This is [[verify-by-mutation]]'s own
instruction, worth a second worked example: the general rule was already "mutate before trusting",
this is the case where even a competent-looking, correctly-scoped test fixture needs it, not just
an enumerated guard set.

See also [[feedback_debug_reports_own_test_list_is_a_claim_not_evidence]] -- same family, the
debug report's own count of new tests ("4 tests -- defect 1's regression lock") is a claim about
intent, not a proof the fixture actually reaches the bug.
