---
name: project_bl_b154_amendment8_sideslip_function_verified
description: BL-B154 amendment 8 (D8-1 sideslip-at-rest function of speed, D8-2 trim, D8-3 take with ball out = U87 "A") reviewed clean against plan and code -- re-anchoring arithmetic worked by hand, debug_api.lua confirmed to have zero diff (no new in-flight key), all check-sum/digest claims re-run.
metadata:
  type: project
---

BL-B154 amendment 8 (DCS video game add-on, Mi-24P one-law flight controller), plan section 1.18,
U87 answered "A". Build `e60a19b0..01a270cd` (four commits). Verdict: **APPROVED**, no required
fixes.

Worth keeping for future amendment reviews on this mechanism:

- **The re-anchoring arithmetic is the one place worth working by hand rather than trusting the
  comment.** `step_steered`'s "first good speed after a take without one" branch
  (`nx.beta_trim = nx.beta_trim - (fn - nx.beta_fn); nx.beta_fn_ok = true`) looks like an arbitrary
  correction term until you substitute `nx.beta_fn = 0.0` (the take-with-no-speed seed) and confirm
  `beta_rest_new == beta_rest_old` algebraically. Doing this caught nothing wrong here, but it is
  exactly the kind of one-line mechanism `[[feedback_check_a_bench_metric_on_the_flight_it_describes]]`-
  style verification would have caught if the sign or the seed value had been wrong — a comment
  saying "the sum does not step" is not itself evidence that it doesn't.
- **`git diff e60a19b0 01a270cd -- <file>` returning nothing is itself evidence, worth stating
  explicitly in the review.** The "no new in-flight key" claim rested on `debug_api.lua` having
  zero diff across the four commits plus `ONE_LAW_KEYS` still counting 20 entries after the merge
  — both checked directly rather than trusting the implementation doc's sentence.
- **A test-wording deviation from the plan ("more than 5° past" -> "more than 5° off") was honest,
  not a loosening**, because the implementer's own docstring stated the actual signed numbers
  (6.51° past one direction, 7.09° short the other) in the same breath as the wording change. The
  habit worth repeating: when a plan's prose and a test's assertion disagree, check whether the
  test's own docstring explains why *before* treating it as a defect.

See also: [[project_bl_b154_amendment7_sideslip_bound_lift_line_approved]],
[[reference_reuse_test_harness_for_independent_digest_check]].
