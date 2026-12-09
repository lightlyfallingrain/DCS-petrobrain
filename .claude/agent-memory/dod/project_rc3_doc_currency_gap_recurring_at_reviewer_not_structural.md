---
name: project_rc3_doc_currency_gap_recurring_at_reviewer_not_structural
description: plans/rc3-chart-measuring/implementation.md and raster-chart-viewer/CLAUDE.md's module listing have fallen stale after a live-feedback batch three times in a row (ruler, harppi, rose) -- Reviewer keeps catching and backfilling it as a Required Fix, which fixes that one batch and not the pattern; process signal for the main loop, not another required-fix line
metadata:
  type: project
---

Three Reviewer-approved batches on `plans/rc3-chart-measuring` in a row have shipped with
`implementation.md` (and, for the rose, `raster-chart-viewer/CLAUDE.md`'s Testing/Structure
module lists) stale after the batch's own live-feedback round, caught each time by Reviewer and
backfilled each time as a Required Fix:

1. Ruler stage — `project_rc3_direct_commits_skip_docs` (reviewer memory): found and backfilled once.
2. Harppi stage (H9-H16/U28-U32) — `project_rc3_harppi_implementation_log_gap_recurrence`
   (reviewer memory): recurred, explicitly noted the first backfill "did not make the pattern stop
   recurring on later batches."
3. Rose stage (R2-R5) — `project_rc3_rose_implementation_log_gap_third_recurrence` (reviewer
   memory): recurred a third time, on the very next batch after note 2 was written, plus the
   *new* gap shape of a new module (`rose.js`) not being added to `CLAUDE.md`'s own listing.
   Confirmed landed correctly at this DoD pass (`b90bcda9`): both required fixes and the optional
   named-constant refinement are in the diff and verified directly.

**This is a 2+ recurrence of the same failure category** (root `CLAUDE.md`'s DoD step: "if this
feature's required fixes match a category seen 2+ times before... add a pattern memory" and
report it as a process signal). Reviewer's own third-occurrence memory already names the
escalation condition: if it recurs a fourth time, the right response is not another required-fix
line in a review, but telling the user directly that a structural fix is needed — e.g. folding
the doc-update into the same commit as the behaviour it describes, or a commit-quality-gate-style
check scoped to this plan's own `implementation.md`/`CLAUDE.md` pair. Each individual catch is
cheap (a few lines, confirmed each time at Reviewer and again at DoD); the cost is that catching
it after the fact has now been shown three times not to prevent the next occurrence.

**For DoD specifically:** this plan's shape (ship a small user-approved change, commit, move to
the next one, no pause for documentation currency) means a *fourth* stage on this same plan
(the eraser, named next in RC-3) should be checked for this exact gap again at DoD time even if
Reviewer's pass does not flag it — the miss is structural to the workflow, not to any one
reviewer's attention.
