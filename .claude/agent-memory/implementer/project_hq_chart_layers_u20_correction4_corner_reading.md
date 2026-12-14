---
name: project_hq_chart_layers_u20_correction4_corner_reading
description: U20 correction 4 (2026-12-14) replaced the Syria 32m chart fit's extrapolated-corner mechanism (U20 correction 3, chartlines.crossing_measurements) with chartlines.read_corners/paper_sheets.resolve_corners, reading each cell's own corner directly from chart ink; corner reading verified sound, but the per-cell verdict/bow model needs an architectural decision still open
metadata:
  type: project
---

`plans/hq-chart-layers/plan.md`'s dated "U20 correction 4" note and
`plans/hq-chart-layers/implementation.md`'s matching section have the full account; this is the
pointer and the one-line status for future sessions.

**What shipped**: `chartlines.read_corners` (ridge search along a cell's own two sides, reusing
`black_score`, iterative re-centring) + `paper_sheets.resolve_corners` (groups cells sharing one
paper sheet at a vertex, votes per axis, excludes a member whose own reading disagrees with the
vote beyond `CORNER_VOTE_CLUSTER_PX` -- see
`feedback_vote_must_exclude_disagreeing_members_not_force_consensus.md`). `fit_cells` takes a
resolved corner as given when there is one; a cell with any corner still `inferred` cannot read
`good`. Replaces `chartlines.crossing_measurements` outright, not stacked alongside it.

**Verified sound**: 99 of 102 interior whole-degree crossings resolve to a directly measured,
cross-cell-consistent position (the other 3 fall back cleanly to a click, zero left with neither).
Navaid gate median improved 663m -> 525m on a fit built from this correction.

**Open, not resolved by this pass** (see
`feedback_hard_pinned_corner_bow_refit_can_blow_up_even_when_correct.md` for the mechanism):
chart-wide per-cell `good` count collapsed 88 -> 16 because hard-pinning a genuinely correct
corner still forces the single-scalar-bow Coons patch (`fit_cells`) to a much larger bow against
unchanged real samples than the old, loosely-nudged corner ever required (median 651m vs 109m on
a random 20-cell sample, same cells, same samples). This is reported as an architectural question
for whoever picks this milestone back up -- whether the verdict bars need recalibrating now that
corners are truly pinned, or whether the bow model itself needs more flexibility (a second term, a
damped/soft corner blend instead of a hard pin, or something else) is not decided and was not
decided by this implementation pass.

Also settled during this pass, not re-litigated: `p36:34`/`p36:35` recorded `not_seam` is a
deliberate, later user override (confirmed against real clicks/results timestamps), not a
detector bug -- left untouched. The 39E meridian seam already had its own `override: seam` entries
and needed no fix.
