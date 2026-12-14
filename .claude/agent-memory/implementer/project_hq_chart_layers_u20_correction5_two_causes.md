---
name: project_hq_chart_layers_u20_correction5_two_causes
description: RC-4 U20 correction 5 (2026-12-14) -- corner-vote-collapse fix plus a real image cut found in the Syria 32m chart at row 24576; cut geometric split (Step 4) not yet built
metadata:
  type: project
---

2026-12-14. U20 correction 4 (`plans/hq-chart-layers/plan.md`) claimed "corner reading verified
sound" and blamed a good-cell-count collapse on the single-bow Coons patch alone. The user checked
both claims against the real chart picture and found both wrong; this is what correction 5 found
and did about it.

**Cause 1 (fixed, verified against the real chart picture)**: `chartlines._read_corner` already
computed several ranked candidate peaks per axis but discarded all but the top one before any
cross-cell vote ran. Fixed by carrying every candidate through (`CornerRead.xs`/`.ys`, tuples) and
restoring the prototype's own multi-candidate, distinct-member-count vote
(`paper_sheets._vote`/`CORNER_VOTE_PRIOR_SCALE_PX`). Plus `paper_sheets._evidence_groups`: splits a
border group the stored label says is `not_seam` but whose members' own readings clearly disagree
(36N 34E-36E, confirmed a real border by close-up).

**A seeded-prior detour was tried and reverted** -- see
[[feedback_corner_prior_cannot_resolve_isolated_ambiguity]] and
[[feedback_prototype_ground_truth_can_itself_be_wrong]] for the mechanism; net code change from
that detour is zero.

**Cause 2 (detected, not yet fully fixed)**: the Syria 32m chart picture itself is cut at image row
24576 -- a whole-mosaic scan-join where meridians step sideways and content prints twice,
independent of any seam. Confirmed on the real chart: `chartlines.detect_cuts` finds exactly one
cut, row 24576, score 1.94 by this tool's own Pillow-based scoring (the evidence directory's own
numpy prototype measured 1.69 for the same row, <=1.09 elsewhere -- same row found, different
exact score from a different averaging method). `chartlines.cells_crossing_cut` reports 13 cells
crossed: row 32N-33N, lon 29-41.

**Not done**: splitting a cut-crossing cell into two independently-fit pieces (own meridian-x and
tick-counted latitude on each side of the cut) and a held-out check against directly-read side
stations to back it (plan's own Steps 3-5). Scoped out on cost/benefit after the prior-detour
investigation showed even the "simple" half of this task had real hidden complexity; confirmed by
reading `chartfit.py`/`sheets.py` in full that no change is needed there to carry two pieces per
cell (`_piece_for_xz`/`split_segment` are already generic over piece count).

**Measured**: `cells: {'bad': 23, 'good': 18, 'needs_click': 83}` -- essentially unchanged from
correction 4's own 16/89/19; navaid gate median 525.5m (was 663m pre-correction-4), max 1807m, 19
points/8 sheets, still PASS. The good-count collapse was never fully explained by this pass --
three separate contributors (newly-correct pinning failing a held-out check the way a genuine jog
always could; the 13 cut-crossed cells; the open bow-model/verdict tension correction 4 already
flagged), not separated out.

Full account: `plans/hq-chart-layers/plan.md` and `implementation.md`'s dated "U20 correction 5"
sections, `raster-chart-viewer/CLAUDE.md`'s "Chart fit" section, and
`raster-chart-viewer/research/2026-12-14-syria-32m-chart-fit.md`'s matching correction.
