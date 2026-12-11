---
name: feedback_stop_and_report_oversized_merged_units
description: When a per-unit fit stage comes back uniformly failing, check whether an earlier assembly/clustering stage produced oversized merged units before tuning the fit stage's own thresholds; even the finest unit (one cell) can still fail for a different reason (hq-chart-layers Stage 2.4b)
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

**Stage 2.4b continuation (U20): the finer unit still failed.** The follow-up design shrank the
unit from a paper sheet to a single 1x1 degree cell, fit with a Coons patch anchored on all four
bounding lines instead of one affine. Same stop-and-report instruction, same outcome at a finer
grain: 0/124 cells `good`, held-out median 481 m (p90 939 m, max 2640 m) — worse than the sheet
fit it replaced. This time the "check the units first" move does not apply (a 1° cell is already
the smallest unit the measured graticule lines bound) — six of the ten worst cells had all four
sides measured (`n_sides=4`, no synthesis), so "not enough data" is ruled out too.

**Resolved, same branch, next session: it was neither of those.** Main loop supplied an
independent control measurement — worst-sample deviation from each segment's own straight chord,
in pixel space, computed directly from the real survey's traces — and it showed the paper itself
bows at most ~8.6 px after a single bow term. That contradicted the 481 m finding outright, which
is what made it a defect to chase rather than a property to report. The actual cause: the fit's
"offset field" (`measured_px - base_model.latlon_to_px(lat, lon)`, which the per-cell curve was
actually being fit to) carried up to ~41 px of curvature *even within one edge's own fit* — far
more than the 481 m could plausibly come from the paper — because the flat affine-on-tmerc base
model diverges from the chart's own (apparently Lambert-conic) projection away from the base
model's fitted central meridian, and most cells sat well off it. See
`feedback_validate_derived_fields_against_direct_measurement` for the generalised lesson, and
`plans/hq-chart-layers/implementation.md`'s "Stage 2.4b correction" section for the full
measurement, cause, and the pixel-space redesign (median dropped to 23.0 m on the same real
data). The "look at the worst cells' actual traces" suggestion below is exactly what the control
measurement did, and it is what found the cause — a general technique worth repeating before
accepting a derived-field finding at face value, not specific to this feature.
