---
name: feedback_affine_refit_rank_deficient_on_three_lines_use_offset_comparison
description: A single cell's 3 non-seam edges (2 lines one direction + 1 the other) cannot uniquely determine a general 6-parameter affine from line-distance residuals -- found a real null-space, not a convergence bug; fixed by comparing raw (dx,dy) offsets instead of refitting an affine
type: feedback
---

raster-chart-viewer's Stage 2.4 seam-ownership mechanism (`paper_sheets.py`) decided which of two
candidate sheets owned a contested seam by refitting a full 6-parameter Gauss-Newton affine per
candidate (`fit_projection_model`, Huber-weighted) and comparing residuals. Porting this unchanged
to Stage 2.4b's per-cell ownership (`resolve_cell_seam_ownership`) failed a new synthetic test
(`test_fit_cells_seam_cell_uses_own_side`) in a way that looked at first like a seeding bug (a
shared seed point let a candidate's Huber sigma, computed from a bimodal residual split, come out
near-zero and catastrophically downweight its own majority data) — fixing the seeding (seed each
candidate from a fit of its own `base` data alone) did not fully fix it.

**The deeper cause, proven empirically, not theorised:** a single cell's three non-seam edges are
always exactly two lines in one direction (e.g. two parallels) plus one in the other (one
meridian), by the grid's own axis-aligned structure. That is not enough to pin down a general
affine from line-distance residuals alone. Fitting 15 perfectly-consistent synthetic points (zero
true residual against three such lines) converged to wildly wrong affine parameters (e.g.
`tx≈25754` against a true `tx=0`) that still fit the training lines to <1 m — a genuine null-space
in the fit, not a convergence failure. No amount of seeding or weighting fixes a fit that is
structurally underdetermined by its own input.

**The fix:** replace the affine-refit comparison entirely with a much cheaper offset-space median
comparison, reusing the `(dx, dy) = measured_px - base_projection_px` offset field the Coons patch
itself already needs (`_edge_sample` for a line control, `_offset_of` for an anchor click — no
refit needed since the target lat/lon is already exact). Each candidate's own offsets give a
median/sigma (`_offset_stats`); a contested seam's own offsets are compared against that median in
ground metres, with threshold `OWNERSHIP_SIGMA_K * max(metres_per_px * sigma_px,
OWNERSHIP_SIGMA_FLOOR_M)`. This sidesteps the rank-deficiency entirely since it never tries to
solve for 6 unknowns from 3 lines.

**How to apply generally:** before designing a "refit a model, compare residuals" decision
mechanism against a small/structured sample (here: always-axis-aligned lines), check whether the
model has more free parameters than the sample's geometry can determine. A fit that reports a tiny
residual on its own training data is not evidence the fit is well-posed — demonstrate it by
perturbing the input and checking the recovered parameters land near the known truth, not just near
zero residual. When the sample under-determines the model, compare in a lower-dimensional space
that the sample *does* determine (here: a per-point offset, not a 6-parameter transform) rather
than adding more regularisation to force convergence to a number that is still arbitrary.
