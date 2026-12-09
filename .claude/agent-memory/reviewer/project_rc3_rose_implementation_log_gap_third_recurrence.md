---
name: project_rc3_rose_implementation_log_gap_third_recurrence
description: plans/rc3-chart-measuring/implementation.md still has no "Rose stage" section after the compass rose (R2-R5) shipped on feature/rc3-compass-rose -- third occurrence of the same gap on this plan (ruler/U-items, then harppi H9-H16/U28-U32, now the rose). raster-chart-viewer/CLAUDE.md's Testing/Structure sections also don't list rose.js/rose.test.mjs alongside the sibling modules.
metadata:
  type: project
---

Reviewing `feature/rc3-compass-rose` (`review-compass-rose.md`, 2026-12-09): the branch builds
R2-R5 of `compass-rose-spec.md` cleanly (sane values, correct Shift-drag no-jump rotation,
persistence round-trip all verified), but `plans/rc3-chart-measuring/implementation.md` ends at
"Harppi stage, live-feedback passes" with no "Rose stage" entry at all, and
`raster-chart-viewer/CLAUDE.md`'s Testing/Structure sections list `drawing.js`, `chart-tools.js`,
`ruler.js`, `harppi.js`, `config-comments.js`, `wheel-pan.js` by name but not `rose.js`/
`rose.test.mjs`.

This is the **third** time this exact gap shape has been found on `plans/rc3-chart-measuring`:
`project_rc3_direct_commits_skip_docs` found and backfilled it once; `feedback_...rc3_harppi_
implementation_log_gap_recurrence` (sic, see
`project_rc3_harppi_implementation_log_gap_recurrence.md`) found it recurred on the harppi's own
live-feedback batch and said the backfill "did not make the pattern stop recurring on later
batches." It has now recurred a third time, on the very next batch after that note was written.

**Lesson for next time, since two prior memories describing this exact mechanism did not prevent
a third occurrence:** reading the memory and citing it in the review is not sufficient — this
project's workflow for `plans/rc3-chart-measuring` (ship a small user-approved change, commit,
move to the next one) structurally does not pause to update `implementation.md` or
`raster-chart-viewer/CLAUDE.md`, and no hook catches it. Treating the gap as a "Required Fix" each
time (as `review-harppi.md` did, and as `review-compass-rose.md` did here) fixes that one batch
and nothing else. If this recurs a fourth time, the right escalation is not another required-fix
line in a review — it's telling the user directly that a structural fix (e.g. a
commit-quality-gate style check scoped to this plan, or folding doc-update into the same commit
as the behaviour it describes) is needed, because three independent review passes catching the
same miss and backfilling it is itself a signal that catching-after-the-fact doesn't work here.
