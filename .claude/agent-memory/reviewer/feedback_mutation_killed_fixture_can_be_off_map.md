---
name: mutation-killed-fixture-can-be-off-map
description: when a per-entry mutation test kills the mutation using a fixture outside the real/registered extent of the thing under test, check separately whether an in-extent fixture could ever have killed it — a passing mutation test is not proof the in-extent scenario is at risk
metadata:
  type: feedback
---

BL-19 Set Mark, review-fix round 3 (`plans/set-mark/review.md`, "Fix-round 2-3 review",
2026-12-11): `_THEATRE_MGRS_BANDS`'s Afghanistan north-to-south cross-band test was reworked to
kill the drop-the-table-entry mutation (round 2's own finding: the original in-extent 34.0/30.0
pairing did not). The fix widened the target to 24.5 degrees N — outside Afghanistan's own real
registered extent (29.7358-38.4958) — paired with a region sized tightly around that off-map
point instead of the file's usual ownship-centred box. Confirmed by direct hand-sweep: no pairing
*inside* the real extent can break the cycle heuristic in this direction at all, so within the
real, in-game map this direction's resolution is already correct with or without the table entry.

The test is not wrong and the implementer's own notes already disclosed the off-map target
honestly — but **"this test kills the mutation" and "this test proves a pilot could hit the bug"
are two different claims**, and the second one is false here. A reviewer checking only "does
dropping the table entry fail this test" (this role's own standing "verify by mutation, per
entry" habit) would mark it caught and move on without noticing the fixture is not reachable in
play.

**How to apply.** Once a per-entry mutation test is confirmed to fail under the mutation, ask one
more question before closing it out: is the fixture that triggers the failure reachable by a real
instance of the thing under test (a real in-game position, a real caller's input range), or does
it require going outside the registered/real-world extent to force the failure? If the latter,
say so explicitly in the review rather than letting a green mutation-kill read as "this direction
is covered for real play" — the mutation can be real and the exposure can still be nonexistent in
practice, the same shape as [[feedback_latent_unreachable_is_not_the_same_as_unexposed]] and
[[feedback_tabulate_only_reachable_rows]] but one step later in the pipeline: those two are about
severity/deferral reasoning before a fix ships, this one is about what a *passing test* is
actually allowed to claim once it does.
