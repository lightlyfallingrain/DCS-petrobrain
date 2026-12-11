---
name: feedback_stop_and_report_oversized_merged_units
description: When a per-unit fit stage comes back uniformly failing, check whether an earlier assembly/clustering stage produced oversized merged units before tuning the fit stage's own thresholds
type: feedback
---

On RC-4 Stage 2.4 (raster-chart-viewer, per-sheet paper-chart alignment), the task's own
instruction was explicit: if the real run shows the approach failing (no sheet reaches "good"),
stop and report with numbers rather than tuning indefinitely. The real run came back 8/8 sheets
`needs_click`, 0 `good`, 0 `bad`.

**The decomposition that explained it was per-edge, not per-sheet.** A per-sheet summary
("needs_click, reason: ownership unresolved") looks like N independent failures. Dumping the
actual numbers for every contested edge (both candidates' median error, σ, and 2σ threshold) for
every edge showed two distinct, measurable failure patterns:
1. A tie: both candidate sheets' own fits "pass" because one of them is a huge merged region
   whose own σ is inflated (σ≈250m on a 56-cell "sheet"), which makes its own acceptance
   threshold so wide it rubber-stamps almost anything.
2. Both candidates fail: the seam itself sits *inside* a merged region's hidden internal
   structure, so neither side's fit — each already absorbing unrelated internal residual — can
   explain it.

Both patterns trace to one upstream cause: an earlier stage (automated seam/edge classification
feeding a union-find assembly step) under-detected real internal seams, so two of eight
"sheets" were really several true sheets merged into one oversized blob. The per-sheet fit logic
itself was correct (proven by 4 synthetic tests on clean data with known affines) — it was being
asked to fit a region that was not single-valued.

**Why this matters for future stop-and-report findings:** when a later stage (a fit, a classifier,
a verdict) fails uniformly across most/all units, the first question is not "which threshold in
this stage is wrong" but "did an earlier assembly/grouping stage hand this stage well-formed
units at all." Check unit sizes/counts against the plan's own sizing assumption (here: ~2x2-3
degree sheets vs. the actual 20- and 56-cell blobs) before touching this stage's own tuning
constants — loosening a threshold to compensate for an upstream sizing defect just papers over it
with a wider, less meaningful acceptance band.

**Practical technique:** write a standalone diagnostic script (not a test) that reimplements the
orchestrator's internal loop one level deeper than the public API returns, printing the raw
intermediate numbers (here: both candidates' fit stats per contested edge) that the public
result type intentionally doesn't expose. This is the fastest way to tell "no data" from "a tie"
from "both sides genuinely disagree," and those three have different root causes and owners.

**Correction (main loop, same day): the upstream cause named above was wrong in its specifics.**
The two blobs merged because a user-reported paper border near 36.2N did not follow a degree line,
and the edge model could not hold it. Seam detection was not the cause. With that border
approximated, the assembly gave 10 sheets matching the tint blocks. **Every sheet still failed:**
a single affine per sheet held out at 110-230 m on sheets with hundreds of controls. So the lesson
holds only in part:
- check the units first;
- then re-test the fit on corrected units before naming the upstream stage as the whole cause.
"Correct on synthetic data" proves the logic, not that the model matches the real paper.
