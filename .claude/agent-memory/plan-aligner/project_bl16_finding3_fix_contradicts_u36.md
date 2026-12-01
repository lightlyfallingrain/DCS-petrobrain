---
name: project-bl16-finding3-fix-contradicts-u36
description: BL-16 full-law review fix round shipped same day without its own plan check, and finding 3's fix (shared feed-forward signal) quietly moved the one side of pitch U36 said "stays as it is"
metadata:
  type: project
---

BL-16 (2026-12-01): a Reviewer's required fix (finding 3, nose feed-forward slews toward `dv_ref`
instead of `a_ref_v`) was implemented and re-reviewed the same day, with no plan check of its own
— the task that asked for this check flagged the gap explicitly. The fix touches a *shared*
signal/cap pair that two earlier, separately-answered user decisions (250→150 "too strong" /
150→250 "OK", U36) relied on being independently tunable (`goal_jerk_nose_up_mps3` 1.5 vs.
`goal_jerk_edge_mps3` 5.0). Making both directions track one underlying signal (`dv_ref`, own jerk
~1.9 m/s³) silently made the 5.0 cap moot and moved the "stays as it is" side (~11° → ~13° peak),
even though the Reviewer's own measured table showed this plainly and called it "acceptable" on
narrow correctness grounds — never reading back against U36's text.

**Why:** a decision answered with two asymmetric knobs, each protecting one side of a user's
two-part verdict ("A too strong, B OK"), is fragile to *any* later fix that collapses the two knobs
into one shared mechanism — the fix can be locally correct and still erase the asymmetry the user
asked for. This is the same shape the user's own BL-16 retro named for M3-U21 + "needed means
needed" (two sound amendments combining badly), but inside a single same-day fix round instead of
across two amendments weeks apart.

**How to apply:** when a review-fix round changes a mechanism that two different `U<n>` entries
rely on for *opposite-direction* behaviour, grep both directions' own numbers in the implementer's
before/after measurements — don't trust "acceptable" from the review that requested the fix (see
[[feedback_change_request_reenters_loop]] if that exists, else: `AGENTS.md`'s own "a change request
re-enters Implementer → Reviewer, and the review that requested it is not the review that would
catch what it breaks" applies just as much to plan-alignment as to Security/Performance). A
same-day fix round with no plan check of its own is exactly where this slips through — always run
the plan check on it, even if nothing in `plan.md` names it as its own amendment.
