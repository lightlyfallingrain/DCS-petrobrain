# Stage 2c gate, run 3 — grid-square method against the real Syria 32m chart

**Date:** 2026-12-10
**Context:** Petrobrain is a hobby add-on for the DCS World flight-simulation video game;
nothing here controls real hardware. This measures whether the Mi-24P-relevant Syria 32m
RasterCharts tile mosaic's printed chart is geometrically close enough to DCS World's own terrain
that a transparent "HQ sheet" (plan Stage 3/4) can be drawn in chart-pixel space and line up with
the ground, within [[U6]]'s bar.

**Verdict: still INCONCLUSIVE, same as run 2 — but run 3 narrows the cause.** Zero of the one
square this run could fully build passed its own held-out sanity check, so per the method's own
rule (plan: *"never report a navaid number from an unvalidated square"*), **zero navaids are
reported against the U6 bar.** Unlike run 2, the failure is no longer "the corners can't be
trusted at all" — run 3 fixes that, and finds a real, previously-undiagnosed geometric effect in
the process — but the held-out residual still sits in the hundreds of metres, roughly 3–50×
over the ~100 m bar, and the cause now looks like the tick/corner *localisation* method's own
precision floor rather than bad luck on any one point.

## What run 3 confirmed first (the decisive fact)

The printed teal grid on this chart is **100 km lines only, with short perpendicular ticks at
10 km spacing along them** — not a dense 10 km line network, which is what
`research/2026-12-08-chart-scale-mgrs.md`'s Findings section asserted and which run 2 built its
(failed) method on. Confirmed two ways this session, independent of that file's own method:

- A visual crop at Aleppo's 100 km crossing (chart px ≈ (18965, 12637)) shows the four
  two-letter MGRS square IDs `BA`/`CA`/`BV`/`CV` in the four quadrants around one crossing, with
  no other full-length teal line visible before the next 100 km crossing.
- A numeric row-count scan along the real vertical teal line through that crossing (±20,000 px)
  found a baseline of ~2–4 matched teal pixels per row (the 100 km line itself) with periodic
  spikes of 15–160+ matched pixels recurring every ~310–314 px — 9,920–10,050 m at 32 m/px,
  i.e. a 10 km tick, not another 100 km line.

A dated correction is now in `raster-chart-viewer/research/2026-12-08-chart-scale-mgrs.md`
("Correction (2026-12-10, hq-chart-layers Stage 2c gate run 3)") — that file's spacing
measurements (32.0 m/px) stand, only what they were measuring is corrected.

## Method actually run

One square: zone 37, easting 300,000–400,000 m, northing 4,000,000–4,100,000 m (MGRS squares
`BA`/`CA`/`BV`/`CV` at its SW corner) — the square containing both Aleppo and Gaziantep.

1. **Corners** (4): seeded relative to a navaid's own measured chart px through a rough global
   affine's *linear part only* (never its translation — gate run 1 found that drifts with
   distance from its own anchor points), then refined with a 2D weighted centroid in a ±150 px
   window against the teal classifier. All 4 found with strong signal (7,600–11,900 matched
   pixels each — real line crossings, not noise).
2. **Ticks** (up to 9 per edge, 36 possible): located with a new band-density method
   (`locate_point_on_line` in `chartfit_solve.py`/`fit_chart.py`) — scan a narrow perpendicular
   band at the predicted position, find the row/column with an anomalous peak of matched pixels
   (not just a weighted centroid in a big window, which run 2 found unreliable), then refine
   sub-pixel. **32 of 36 located** (all 9 west, all 9 east, all 9 south, 5 of 9 north).
3. **Seeding direction matters, and differs by edge** (the one real fix this run made, see
   below): south/north edges' ticks are seeded by straight-line interpolation between their own
   two corners; west/east edges' ticks are seeded the same way as the corners — anchored
   directly off the navaid — because corner-to-corner interpolation along that direction was
   tried first and found to drift.
4. **Fit with held-out validation** (`fit_square_with_holdout`): every 3rd point held out
   deterministically, train on the rest, try affine (degree 1) then escalate to a full quadratic
   (degree 2) if not sane. Degree 2 was chosen; still not sane.

### The real effect found: curvature within one 100 km square, not just across the mosaic

Seeding every tick by straight-line interpolation between its edge's two corners (the natural
first design, and what the first attempt in this run used) works well for south/north edges but
is **measurably wrong for west/east edges**: the located tick drifts 20–45 px (640 m–1.4 km) off
the straight-line prediction, growing from each corner toward the edge's midpoint, then shrinking
again toward the far corner — a bow, not noise. This is gate run 1's own meridian-convergence
finding (good column/longitude agreement, poor row/latitude agreement across the ~1,000 km
mosaic) showing up again **within a single 100 km square**. Seeding west/east ticks the same way
as corners — anchored off the navaid, not interpolated between corners — finds the same real tick
positions (confirmed: both seeding methods converge on the same located point for every west/east
tick, to within a few px) while avoiding the interpolation bow. This is now how
`_build_square_fit` seeds every edge (`raster-chart-viewer/tools/fit_chart.py`).

This fix narrowed the held-out median from 440.0 m to 409.8 m — real, but small next to the
~100 m bar.

### Per-square held-out residual

| square (UTM zone/easting/northing) | degree chosen | held-out median | held-out max | n train | n holdout | sane (≤100 m)? |
|---|---|---|---|---|---|---|
| 37 / 300000 / 4000000 | 2 (quadratic) | 409.8 m | 5,533.4 m | 25 | 11 | **no** |

(Degree 1/affine was tried first: median 661.4 m, also not sane, before escalating.)

**A training-set diagnostic** (fit degree 2 on every point, train and would-be-holdout together,
to see which specific points are driving the number rather than only the held-out subset) shows
the same picture is not one bad outlier distorting an otherwise-good fit: median residual 356.5 m
across all 36 points, and **27 of 36 points sit between 90 m and 980 m** — a broad spread, not a
tight cluster with a couple of flyers. One point, a south-edge tick nearest the SW corner, is a
clear gross outlier (4,593–5,004 m, ~155 px off-axis from its prediction — almost certainly a
wrong feature matched, not the intended tick) and is excluded from that 27; even excluding it,
the bulk of points remain 2–10× over the bar. See `stage2-gate-report-run3.svg` for the residual
vectors (red = over 200 m, the colour nearly every point in this square gets).

**Reading this:** the residual is **coherent in direction within each edge** (e.g. every south
tick's vector points the same general way) but **not coherent in magnitude** — it does not look
like a single missing polynomial term (degree 2 already tried, with a near-zero synthetic-data
sanity check confirming the escalation logic itself is correct — see Tests). It looks like the
**tick/corner localisation method's own precision is limited to several hundred metres on this
printed chart**, not tens of metres: DXT5 block-compression artefacts (documented in runs 1/2) and
the fact that a "peak" in matched-pixel count over a few-pixel-wide tick mark is itself a coarse
estimator both plausibly contribute, but this run did not isolate which dominates.

## Navaids

**None are reported against the U6 bar** — the only square built is not sane, and the method's
own rule is that a navaid number from an unvalidated square is never reported, sane or not.

| id | type | sheet | square | status |
|---|---|---|---|---|
| ALEPPO VOR/DME-NDB | VOR/DME, NDB | 1_2 | 37/300000/4000000 | **excluded** — no distinct printed symbol found (see below); used only as context, never counted |
| GAZIANTEP VOR/DME | VOR/DME | 1_2 | 37/300000/4000000 | symbol confirmed (small 5-pointed star, chart px ≈ (20947, 9731)); **square not sane, so its residual is diagnostic only, not reported as an acceptance measurement:** 1,279.5 m, bearing ≈350° against the current (untrustworthy) fit |

**Aleppo's symbol is confirmed ambiguous, correcting `stage2-gate-report-run2.md`.** That report
called Aleppo a "clean, well-isolated printed symbol (high confidence)". Direct visual inspection
this run found only the "VOR DME-NDB ALEPPO" text box with a leader line, a generic open-circle
settlement marker (used throughout the chart for villages, not navaid-specific), and a separate
filled disc with a partial white stripe near a "Fl" label (an airport/ARP marker) — **no distinct
navaid symbol separate from those**. This matches the task's own explicit warning verbatim ("the
'VOR DME-NDB' text box's symbol is not obvious; a box or leader line alone is not a symbol") and
is the correct call: Aleppo is excluded from the counted table.

Time did not allow visually confirming symbols for the other candidates this run identified as
clear of the zone boundary (Deir ez-Zor, Diyarbakir, Konya) before the per-square residual floor
made collecting more points moot — see Recommendation.

**Median/max vs U6:** not evaluable — 0 sane squares, 0 points, well under the "≥12 navaids on
≥4 sheets" floor, so passed=false with reason "0 points, need at least 12" is the honest
machine-produced verdict (`grid100-gate`'s own JSON output), not a number to compare against
100 m/200 m.

## Zone-boundary handling (36°E, zone 36/37)

Per the coordinator's mid-task note: the square actually built, easting 300,000–400,000 m in
zone 37 (the "C" column, crossing IDs `BA`/`CA`/`BV`/`CV`), is comfortably clear of the 36°E
zone 36/37 boundary — the boundary cuts through zone 37's "B" column (easting ≈217,000–235,000 m,
per the note) and zone 36's "Y" column (easting ≈700,000–783,000 m) on the other side; a "C"
column square is a full, untruncated 100 km square, not touching either truncation. This was
checked explicitly before building the square, not assumed.

Beyond this square, every remaining navaid candidate's longitude was checked against 36°E before
being considered further: Gaziantep (37.47°E), Deir ez-Zor (40.15°E), Diyarbakir (40.19°E) and
Konya (32.56°E, zone 36, well clear from the other side) are all safely interior to their zones.
Damascus (36.47–36.6°E) and Latakia (35.95°E) were identified as straddling or close to the
boundary and were **not** pursued this run, per the note's own recommendation to prefer navaids
away from it. Palmyra was dropped from consideration entirely — `beacons.lua` has an
`AIRPORT_HOMER` entry for it but no `VOR_DME`/NDB/TACAN beacon found by name search, so it likely
has no navaid in this DCS version (run 2 had matched it ambiguously; this run does not repeat
that).

## Problems found

1. **Corner-to-corner straight-line interpolation is wrong for ticks along a north-south
   (constant-easting) edge** — the curvature finding above. Fixed this run by seeding those
   ticks the same way as corners (anchored off the navaid through the rough affine's linear
   part), not by interpolation. South/north (constant-northing) edges keep interpolation, which
   measurably works well there (small, consistent residuals, not shown as outliers in the
   diagnostic table).
2. **A single tick (south edge, nearest the SW corner) is a gross outlier** (~155 px / ~5 km
   off-axis) — most likely the band-density detector locking onto an unrelated nearby teal
   feature rather than the intended tick, since it sits roughly midway between the true corner
   and the true first tick rather than near either. Not root-caused this run; worth a targeted
   look (e.g. require the located peak to also be within some multiple of the expected tick
   spacing from the nearest corner) before reusing this method on another square.
3. **Even after excluding that outlier, residual across the square sits in the hundreds of
   metres**, which is the real blocker for the U6 bar. This is not explained by seeding, by the
   degree of the polynomial (quadratic already chosen, and the escalation machinery itself
   checks out against synthetic data — see Tests), or by one bad point; it looks like the
   precision ceiling of locating a thin printed line/tick on this specific chart series via a
   band-density pixel count, consistent with (but not isolated to) the DXT5 block-compression
   artefacts runs 1 and 2 already documented.
4. `beacons.lua`'s `position`/`positionGeo` fields were used correctly throughout (`position`
   only, per the plan) — no issue found there this run.

## Recommendation

Collecting more navaids/squares with the current tick-localisation method will not, on this
evidence, bring the residual under the U6 bar — the floor looks like several hundred metres
regardless of which square or navaid is measured. Before trying another square, the next session
should either (a) find a way to localise a tick/crossing to single-digit chart px rather than the
tens-of-px precision the band-density method currently achieves (e.g. sub-pixel edge-fitting
along the known line direction rather than a peak count), or (b) revisit whether ~100 m is
achievable from this chart series at all, given the print/compression artefacts documented across
all three gate runs, and bring that back to the user as an [[U6]] re-examination rather than a
fourth gate run on the same method.

## Reproducible test

Scratch scripts for this run (not committed, per the task's "never commit chart images or
extracted DCS data" and "keep scratch outside the repo" — `/tmp/.../scratchpad/chartfit3/`):
`scan_ticks.py` (the decisive-fact row-count scan), `grid_crop_tool.py` (gridline-annotated crop
helper used to pin down symbol pixel positions by eye), `debug_square.py`/`debug_ticks.py`/
`debug_ticks2.py`/`debug_fit_detail2.py` (the seeding-method comparison and per-point residual
diagnostics quoted above), `build_report_svg.py` (builds `stage2-gate-report-run3.svg`). The
committed, reusable method lives in `raster-chart-viewer/tools/fit_chart.py`'s new
`grid100-gate` CLI command and `chartfit_solve.py`'s new polynomial-fit/holdout machinery — run
with:

```
raster-chart-viewer/.venv/bin/python tools/fit_chart.py grid100-gate \
  --navaids <navaids.json> --rough-affine <rough_affine.json> \
  --dcs-install "<DCS install>" --terrain Syria --tier 32m \
  --report-out <report.json> --svg-out <report.svg>
```

(This session used a disposable scratch venv with `pillow`+`pyproj`, since neither subproject's
own venv has both — see `raster-chart-viewer/.venv` lacking `pyproj` and `world-model/.venv`
lacking `pillow`'s DDS-decode usage together; established pattern, not new this run.)
