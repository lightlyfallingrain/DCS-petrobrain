---
name: project-hq-chart-layers-single-affine-insufficient
description: hq-chart-layers Stage 2c gate failed (~50x over) because a single global affine cannot fit a real tmerc projection over a ~1000km chart mosaic -- expected per the plan's own U1, not a defect
metadata:
  type: project
---

Stage 2b/2c of `plans/hq-chart-layers/plan.md` (2026-12-10): a single global 6-parameter affine
fit from 7 hand-picked graticule crossings, checked against 9 DCS navaid/airfield control points
across 5 chart sheets, failed the U6 gate by roughly 50x on the median (5061.5 m vs. a 100 m bar;
full numbers in `plans/hq-chart-layers/stage2-gate-report.md`).

**Why this is expected, not a bug:** Syria's RasterCharts 32m mosaic is ~1000 km wide. A single
affine approximates a real `tmerc` projection as one flat, non-rotating linear map; the true
projection's meridian convergence and curvature grow with distance from the projection's central
meridian and compound over that distance. A direct check (two same-latitude graticule points 88 km
apart) found excellent column/longitude agreement (2 px off) but a 3.3 km row/latitude
disagreement, in the direction real meridian convergence predicts — not picking noise. The model's
own held-out grid point showed the same ~3000 m-scale error independently. Three independent
measurements agreeing is strong evidence this is the model's structural limit, matching the plan's
own U1 anticipated outcome ("~100 m everywhere is not reachable without a dense warp").

**Coherence read (for U1's 2d gate):** not uniformly coherent — one sheet (Incirlik/Adana, only
~13 km apart) showed near-opposite-direction residual vectors, which is the plan's own definition
of "irregular." Other sheets (Mezzeh/Palmyra) were coherent. Mixed evidence like this should be
reported per-sheet, not collapsed into one coherent-or-not verdict.

**How to apply:** if a future stage attempts 2d (feature-anchored, per-sheet correction) or a denser
warp, expect per-sheet pieces to matter far more than a single global model — this measurement is
evidence *for* needing per-sheet anchoring, not evidence that the measurement approach was flawed.
