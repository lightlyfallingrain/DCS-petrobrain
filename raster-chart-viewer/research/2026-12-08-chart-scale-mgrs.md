# Chart scale from the printed MGRS grid — Syria 32m tier

**Date:** 2026-12-08
**DCS version:** 2.9.32.30490 (read from `/mnt/f/Games/DCS World/autoupdate.cfg`, `"version"` field).
**Theatre:** Syria, `RasterCharts/rasterCharts.zip` (32m and 64m tiers; `0.25M/`-style Caucasus
layout not involved).

### Question

RC-3 needs ground metres per base-level pixel on the Syria 32m tier before any distance is shown
to the user. `registration.py`'s `scale_m=64.0` fit and the earlier recon's `32m`/`64m` filename
prefix were both *inferred*, never checked against something printed on the chart. The chart tiles
carry a light-blue/teal printed MGRS grid (user, 2026-12-08); this investigation measures that
grid's pixel spacing against its known ground spacing, in several parts of the 32m mosaic, to
confirm or refute the 32 m/px hypothesis (predicting 3,125 px per 100 km major line, 312.5 px per
10 km tick).

### Method

1. Used `raster_chart_viewer`'s own `discovery`/`mosaic`/`ddsmip` modules (already in the repo,
   not reimplemented) to decode real `.tif.dds` tiles from the installed zip, in memory, read-only.
2. Assembled 8-tile-wide or 8-tile-tall strips (8192 px) anchored in five places across the 32×32
   tile, 4×4-sheet 32m mosaic: NW, NE, SW, SE and a centre block, per `mosaic.py`'s own
   sheet/level→column/row convention.
3. **Found the grid color by direct pixel sampling, not by assumption.** The chart actually prints
   **two separate overprinted grids in different colours**, confirmed by cropping and visually
   reading the decoded tiles (Pillow-decoded PNGs, Read-tool inspection):
   - A **black** lat/lon degree graticule with its own tick-mark comb (labelled e.g. `35N`, `36E`,
     `37N`, `30E` in the crops — these are latitude/longitude degree lines, not UTM/MGRS, and match
     real-world degree values for the chart content shown, e.g. `35N`/`36E` next to `SAFITA`, Syria,
     which sits at 34.82°N 36.12°E).
   - A **teal/cyan** UTM grid (RGB roughly (50–115, 110–154, 101–154) sampled directly off a
     confirmed grid-line pixel — clearly G≈B, both well above R, distinct from the chart's pastel
     water fill which is much brighter, B>G>R, e.g. (170, 213, 244)), carrying two-letter 100 km
     MGRS square IDs printed in the same teal ink (`TG`, `UG`, `QB`, `QA`, `TF`, `FR`, `GR`, `FQ`,
     `GQ`, `CJ`, `UN` were read off various crops) at the lines' intersections/margins. **This teal
     grid is the one the user means.**
4. Classified teal pixels with `(g - r > 20) and (b - r > 10) and (g > 70) and (abs(g - b) < 45)
   and (r < 160)`, tuned against the sampled color above and checked to exclude water fill and dark
   navy elevation-label text (sampled separately, both fail the test).
5. **A single full-strip color scan is not enough** — forest/scrub landcover, hydrography (wadis,
   lakes), and dashed political-boundary lines all partially match a loose teal/green test and
   swamp a naive per-column or per-row histogram. The working method: find the **true grid line**
   first as the row/column whose teal hits span almost the *entire* strip width/height (a real grid
   line is long and straight; terrain and hydrography features are not), then search for regularly
   spaced tick/line crossings only in a narrow band around that true line. This cut false positives
   enough to get clean, periodic measurements; a handful of regions still returned no clean match in
   the specific 8-tile window sampled (see Unresolved) rather than a wrong number.
6. Cross-checked several of the automated findings against direct visual crops (zoomed, un-resized,
   so no blur loses the 1–2px-wide line) — e.g. the SE region crop shows a crisp teal cross with the
   100 km squares `FR`/`GR` (left/right) and `FR`/`FQ` (top/bottom) directly labelled on either side
   of the lines, which is a semantic confirmation that these particular lines are the 100 km
   boundaries, not just 10 km ticks.
7. Measured pixel spacing between consecutive teal lines (interpreted as 10 km apart — see
   Findings) via a sub-pixel weighted centroid of the teal score in a narrow window around each
   candidate, then converted to m/px assuming 10,000 m per spacing.

### Findings

- **The printed grid is a full UTM/MGRS line network at 10 km spacing, not "100 km major lines
  plus 10 km tick marks".** — **evidence:** reproduced-locally (visual crops at full resolution
  show multiple full-height/full-width teal lines recurring every ~310 px within a single tile,
  each the same visual weight, not a bold major line with short perpendicular ticks). This refines
  RC-3's working assumption ("Major grid lines 100 km and minor ticks 10 km", quoting the user's
  stated understanding) — the 100 km MGRS square boundaries exist and are identifiable (by the
  two-letter square ID changing across them, confirmed visually for one such boundary near the SE
  sample), but visually they are not drawn any differently from the 10 km lines between them; this
  matters for a calibration/drawing tool, which should target *any* teal grid line, not hunt for a
  bolder one.
- **Measured spacing between consecutive teal grid lines, by region** (each from an independent
  8-tile strip; "n" is how many consecutive-line gaps were averaged):

  | region | axis | spacing (px) | n | m/px |
  |---|---|---|---|---|
  | NW (sheet `ab`/`aa` boundary area, tile row 8) | horizontal (easting) | 317.2 | 2 | 31.53 |
  | NE (tile col 27) | vertical (northing) | 313.5 | 7 | 31.90 |
  | SW (tile row 27) | horizontal (easting) | 311.7 | 5 | 32.08 |
  | SW (tile col 4, rows 24–31) | vertical (northing) | 316.0 | 2 | 31.65 |
  | SE (tile row 27, cols 24–31) | horizontal (easting) | 308.0 | 2 | 32.47 |
  | Centre (tile row 15, cols 12–19) | horizontal (easting) | 312.0 | 1 | 32.05 |

  — **evidence:** reproduced-locally (measured against real decoded tile pixels; SE and the NW
  anchor point were additionally confirmed by eye on an un-resized crop, the others by the
  span-filtered automated detector alone, cross-checked for plausibility against the 312.5 px
  prediction). **Source:** probe scripts in this session's scratch area (not committed; see
  Reproducible Test).
- **Superseded by the long-span measurement below.** The single-interval mean (31.9 m/px, ≈3%
  spread) described in this bullet was based on gaps of ~310 px each, so most of that spread was
  line-centroid error, not scale variation — see "Long-span measurement" below for the tightened
  result (32.0–32.1 m/px, consistent with exactly 32.000) and the updated overall verdict.
- **No evidence of significant anisotropy or regional non-uniformity.** The one region with both
  axes measured (SW) gives 311.7 px (horizontal) vs 316.0 px (vertical), 1.4% apart — within the
  overall measurement spread, not a distinct effect. Horizontal-axis measurements (NW, SW, SE,
  Centre: mean 312.2 px) and vertical-axis measurements (NE, SW: mean 314.8 px) are likewise close.
  — **evidence:** inferred (small sample, see Unresolved).
- **Grid tilt (background only, out of scope per the user's 2026-12-08 decision):** both the black
  degree graticule and the teal UTM grid are visibly tilted a few degrees from chart-vertical in
  every sample crop, and the two grids are tilted at visibly *different* angles from each other
  (consistent with UTM grid convergence vs. a lat/lon graticule) — not quantified, not needed for
  this milestone.
- **64m tier uses a visually different chart series and grid rendering, not re-measured this
  session.** A quick crop of the 64m tier (`64maa00` area, matching the 2026-09-03 recon's
  "ONC-style, paler relief, green lowland tint" finding) shows a grayscale relief base with a grid
  that did not match the 32m tier's teal color signature at the sampled location — consistent with
  session 3 of `world-model/research/2026-09-03-m2-rastercharts-recon.md` already finding the 32m
  and 64m tiers are two different printed chart series. Precise 64m grid-spacing measurement was
  not completed (see Unresolved); the structural argument for 64 m/px (both tiers' mosaics cover
  the same ~1,049 km theatre width — 4×4 sheets × 8 tiles × 32 m at the 32m tier now
  *measured*-confirmed, vs 2×2 sheets × 8 tiles at the 64m tier, which only self-consistently covers
  the same ground if its own per-pixel scale is exactly double) still holds and is now stronger
  since the 32m anchor is measured, not just inferred — **evidence:** inferred.

### Long-span measurement (2026-12-08, follow-up)

The single-interval measurements above (~310 px each) were dominated by line-centroid error, not
scale variation — a ±2 px centroid error on a 310 px gap is already ~0.6%. This follow-up measures
**spans of 10+ consecutive 10 km intervals** instead, so the same ±2 px endpoint error becomes
~0.02–0.07% of the span: a far tighter per-measurement bound, which is what lets the spread across
different lines be read as a real cross-check rather than being swamped by centroid noise.

**Method.** A guided tick-to-tick stepper (`probe45_stepper.py`, this session's scratch area):
starting from a known-good anchor (a teal-grid crossing already confirmed, visually or by the
span-filtered detector, in the first pass), it walks one 10 km interval at a time, using the
previous measured spacing as the prediction for the next tick's position, then refines that
position with a sub-pixel weighted centroid in a small local window (±20–22 px) around the
prediction. This is necessary because the teal grid line **drifts** in the cross-axis as you move
along a long strip (observed ~0.06 px of drift per px of travel, consistent with the UTM grid being
tilted a few degrees against the pixel grid — same tilt noted as background in Findings above) —
a fixed detection band or a whole-strip scan loses the line or latches onto an unrelated
terrain/hydrography feature over spans this long; stepping with a strong local prior does not. Each
step also re-tracks the cross-axis position between predicted ticks (`track_y_for_x`/
`track_x_for_y`) so the predicted window follows the drift rather than assuming a straight line.
Two earlier approaches were tried and abandoned before this one: a single fixed band for the whole
strip (fails on drift) and a continuous histogram/trace built across the whole span (still picked
up false ticks from noisy terrain zones) — both superseded by the guided stepper, which only ever
disambiguates one small window at a time against a good prior.

**Per-span results** — "n" is the verified count of 10 km intervals between the span's first and
last successfully tracked tick (every intermediate tick printed and inspected, not just assumed):

| region | axis | span (px) | n (intervals) | m/px | confidence |
|---|---|---|---|---|---|
| NW | horizontal | 4714.4 | 15 | 31.82 | high — clean, consistent per-step spacing throughout |
| NE | vertical | 9529.7 | 30 | 31.48 | high — longest run, spacing drifts smoothly 310→327 px, no jumps |
| SW | horizontal | 8723.0 | 28 | 32.10 | high — tightest run, spacing stays within 307–315 px for 27 of 28 steps |
| SW | vertical | 4191.9 | 13 | 31.01 | **low** — meets the 10-interval minimum only barely; per-step x position jumps ±50–100 px between steps (vs. a few px elsewhere), suggesting the tracker partly followed a less clean feature |
| SE | horizontal | 7186.3 | 23 | 32.01 | high |
| Centre | horizontal | 9198.2 | 30 | 32.62 | high — long, consistent run |
| Centre | vertical | 6816.5 | 22 | 32.27 | high |

— **evidence:** reproduced-locally (all seven are real decoded-tile measurements against the
installed zip; per-step spacing printed and inspected for each, see Reproducible Test). Attempts at
NW-vertical and SE-vertical did not reach a 10-interval run this session (best NW-vertical attempt
reached 5 intervals across 4 tried columns; best SE-vertical reached 2 intervals across 4 tried
columns) — reported in Unresolved, not counted here.

**A separate anomaly, excluded from the table:** two independent NE-horizontal anchors (tile row 3
and row 6) each tracked 28 intervals approaching the mosaic's eastern edge (x→32768, the chart's
own right-hand edge) and showed per-step spacing *decreasing monotonically* as the run approached
the edge (from ~310–315 px down to ~282–285 px), giving whole-span results of 34.01 and 32.52 m/px
respectively — both outliers against the rest of this table, and the *trend* (not noise) appearing
independently on two different rows is itself notable. This is most consistent with either a real
print/scan irregularity near the physical edge of the original paper sheet, or the tracker drifting
onto a parallel chart-border/frame element as the true grid signal fades near the mosaic's hard
edge — not resolved this session (see Unresolved). **Evidence:** reproduced-locally for the
measurement itself; inferred for the explanation.

**Mean and spread.** Simple mean of the 7 valid spans: **31.90 m/px** (min 31.01, max 32.62, a
1.61 px-equivalent / 5.0% range). Excluding the one low-confidence point (SW vertical): mean
**32.05 m/px** (min 31.48, max 32.62, 3.6% range). A px-span-weighted combination (total verified
intervals × 10,000 m ÷ total px, i.e. treating all 7 spans as one long composite ruler) gives
**31.97 m/px**; weighted and excluding SW-vertical gives **32.06 m/px**.

**Consistency with exactly 32.000 m/px:** yes. Every combination above (31.90–32.06 depending on
whether the one low-confidence point is included) sits within 0.3% of 32.000, well inside the
3.6–5% region-to-region spread of the individual measurements. **The per-measurement statistical
precision is tight — each individual long-span value is good to well under 0.5% from endpoint-
centroid sensitivity alone** (e.g. Centre-horizontal: a conservative ±5 px error at each of two
endpoints over a 9198 px span is ~0.11%) — **evidence:** inferred (error-propagation argument, not
independently re-measured). **But the honest uncertainty bound on the true constant is the
3.6–5% region-to-region spread, not that per-measurement precision** — the different lines
disagree with each other by more than any one line's own centroid noise can explain, so something
region- or line-dependent (print texture near the tracked line, non-uniform JPEG/DXT5 compression
artefacts, or genuine small local non-uniformity in the original scan) is the real limiting factor,
not sub-pixel centroid error. **32.000 m/px remains the best simple value** — it is centred in the
observed range and matches the tier's own `32m` filename convention — **evidence:** inferred.

**Anisotropy check.** Horizontal-axis spans (NW, SW, SE, Centre): 31.82, 32.10, 32.01, 32.62,
mean 32.13. Vertical-axis spans (NE, SW, Centre): 31.48, 31.01, 32.27, mean 31.59 — a 1.7%
gap. Excluding the low-confidence SW-vertical point, the vertical mean rises to 31.88 (NE, Centre
only), narrowing the gap to 0.8% — smaller than the region-to-region spread above. The two regions
measured on **both** axes give a consistent direction (horizontal reads slightly higher than
vertical: SW +1.09 px-equiv/3.4%, Centre +0.35/1.1%), which is suggestive, but with only two
paired regions and one of the three vertical points flagged low-confidence, **this is not
distinguishable from the same region-dependent noise found above** — **evidence:** inferred, and
explicitly not strong enough to assert a real axis-dependent scale difference. More vertical-axis
long spans (particularly a clean NW- or SE-vertical run, which this session could not get past 5
intervals) would be needed to settle it.

**Updated overall verdict:** **32.000 m/px for the Syria 32m tier is well supported** and is the
recommended constant. The long-span method tightens the earlier ±1.5% single-interval spread's
*measurement* component to well under 0.5% per span, but the *cross-line* spread (3.6–5%,
narrowing to ~2.5% among the six high-confidence spans) is real and larger — most plausibly a
region/texture-dependent effect on the centroid-refinement method rather than true scale
non-uniformity, since it does not correlate with position in a way that would indicate a projection
or stitching defect (the one clear exception being the NE-horizontal mosaic-edge anomaly, which is
excluded and flagged separately). No anisotropy finding rises above that same noise floor.

### Correction (2026-12-10, hq-chart-layers Stage 2c gate run 3)

**The "full UTM/MGRS line network at 10 km spacing" claim above (Findings, first bullet) is
wrong.** The printed teal grid on the Syria 32m tier is **100 km lines only, with short
perpendicular ticks at 10 km spacing along them** — the "100 km major lines plus 10 km tick marks"
model this same bullet says it was refining *away from* was the correct one.

**Evidence, direct and independent of this note's own method:** a visual crop at Aleppo's 100 km
crossing (chart px ≈ (18965, 12637)) shows the two-letter MGRS IDs `BA`/`CA`/`BV`/`CV` labelled in
the four quadrants around a single crossing, with no other full-length teal line visible between it
and the next 100 km crossing. A numeric row-count scan along the vertical teal line spanning
±20,000 px from that crossing (gate run 3's own `scan_ticks.py`, scratch, not committed) found a
**baseline of only ~2–4 matched teal pixels per row** (the 100 km line itself, one to a few pixels
wide) with **periodic spikes of 15–160+ matched pixels recurring every ~310–314 px** — a short tick
mark crossing the line, not another full-length line. 310–314 px at 32 m/px is 9,920–10,050 m,
confirming the tick spacing is 10 km, exactly as this note's own spacing table (above) measured —
**the spacing measurement itself was never wrong; what it was measuring was mischaracterised.**

**Why the original method read ticks as full lines:** step 3's own true-line detector looks for the
row/column whose teal-hit span is close to the *strip's* full width/height, which a long tick
reaching across an 8-tile (8,192 px) strip can still satisfy if the strip happens to be centred
near a 100 km line itself (the ticks sampled run perpendicular *through* it) — the method never
distinguished "this row has teal spanning the strip" (true of the 100 km line, and of any other row
that happens to intersect enough other teal features) from "this row is itself a second 100 km
line" without checking for the MGRS square ID changing across it, which step 6's crops did do for a
few points but the spacing-table rows did not do for all of them. The long-span stepper (10+
km-interval method) measured real, consistent 10 km spacing throughout — that result stands — but a
tick is not a line, and the gate-run-3 visual/numeric check above is a direct, independent
confirmation that it is not.

**Consequence for RC-3 and for any future chart-overlay work:** drawing or hit-testing against "the
grid" above 10 km scale must track the 100 km lines specifically (by their MGRS ID change across
them, as `fit_chart.py`'s `grid100-gate` command does — `raster-chart-viewer/tools/fit_chart.py`,
hq-chart-layers Stage 2c), not assume a dense 10 km line mesh exists to snap to directly.

### Reproducible Test

Probe scripts lived in this session's scratch area
(`/tmp/claude-1000/s/762382018130/scratchpad/probe*.py`, not committed — scratch, and nothing
chart-derived is kept). The reusable method, to re-run against the real install:

1. Use `raster_chart_viewer.discovery.discover_terrains`, `.mosaic.MosaicGrid`,
   `.ddsmip.decode_mip` to decode an 8-tile-wide (or tall) strip anchored at any `(row, col_start)`
   in the 32m tile grid (`MosaicGrid(tiles32.keys())`, `tiles_wide`/`tiles_tall` both 32 for Syria).
2. Classify a pixel as "teal grid" with `(g - r > 20) and (b - r > 10) and (g > 70) and
   (abs(g - b) < 45) and (r < 160)` (RGB from `Image.convert("RGB")`).
3. For each row (or column), compute teal-hit **span** (max − min matching x, sampled every 2px);
   the row/column with the largest span close to the strip's full width/height is the true grid
   line, not a terrain/hydrography false positive.
4. Along a ±20px band around that true line, build a per-column (or per-row) teal-hit count
   profile; cluster columns within 10px of each other and take each cluster's hit-weighted
   centroid — these centroids are the grid-line crossings; consecutive centroid differences in the
   250–450 px band are 10 km line spacings.
5. Sanity-check any automated result against a full-resolution (un-resized) crop around the
   reported centroids — a genuine crossing shows a clean perpendicular teal "+"; a false positive
   usually turns out to be a wadi, dashed boundary, or forest-edge antialiasing instead.

**Long-span follow-up method** (`probe45_stepper.py`), to re-run or extend:

6. From a known-good anchor crossing (one found by steps 1–5 above, or any crossing already
   confirmed by eye), step forward and backward one 10 km interval at a time. At each step,
   predict the next crossing's position as `previous_position + last_measured_spacing`, then (a)
   re-track the line's cross-axis position at the predicted coordinate in small increments
   (`track_y_for_x` / `track_x_for_y`, following drift rather than assuming a straight line), and
   (b) refine the predicted position to a sub-pixel weighted centroid in a ±20–22 px window
   (`refine_centroid_h` / `refine_centroid_v`). Update the spacing estimate from the newly measured
   interval before taking the next step. Print every step's position and spacing so a human can
   spot where a run goes bad (an early warning is `x`/`y` jumping far more between one step and the
   next than it did for the rest of the run, as happened for the SW-vertical run flagged
   low-confidence above).
7. A run ends naturally at "no centroid near …" (teal signal lost — usually the mosaic edge or a
   genuinely noisy local patch) or "lost the line" (cross-axis tracking failed); the verified
   interval count is the number of steps between the first and last successfully measured tick,
   printed explicitly, not assumed from the requested `fwd`/`bwd` step counts.
8. Clamp every pixel-index computation to the strip's actual width/height — a prediction can land
   at or past the mosaic edge (observed both as `x`/`y` at the 32768/1024 boundary and, with the
   unclamped version of this script, as an `IndexError`), which is expected near an edge anchor and
   not itself a defect.

Command used throughout: `/home/sg/Code/DCS-petrobrain/raster-chart-viewer/.venv/bin/python
<script>.py` (Pillow 13.0.0 present in that venv; numpy is **not** installed there — everything
above was done with stdlib + Pillow only, per the task's instruction not to install new packages).

### Possible Approaches

For Architect, on turning this into a scale constant for RC-3:

- **A single `SYRIA_32M_METRES_PER_PIXEL = 32.0` constant is well supported**, now by both passes:
  the long-span follow-up's combined estimates (31.90–32.06 depending on how the one
  low-confidence point is weighted) sit within 0.3% of 32.000, and every individual long-span
  value but the flagged low-confidence one is within ~2% of it. The remaining ~2.5–5%
  region-to-region spread is larger than any single span's own centroid-noise floor (estimated well
  under 0.5%), so it is read as a real but small region/texture-dependent effect on the measurement
  itself, not evidence against a flat constant — a flat constant is defensible for RC-3's "ruler"
  instrument regardless, since a paper-chart ruler does not correct for scan noise either.
- The follow-up's wider-window, long-span pass (above) is that second pass, and did tighten the
  spread estimate as expected. If still more confidence is wanted: NW-vertical and SE-vertical
  still have no 10+-interval run (see Unresolved), and the NE-horizontal mosaic-edge anomaly is
  unexplained — trying a different anchor column/row further from the mosaic edge for NE-horizontal,
  or widening the local search window further for NW-/SE-vertical, would close those gaps without
  new code, only more runtime of the same probe.
- **Do not reuse `world-model/src/raster/registration.py`'s `scale_m=64.0` for Syria 32m** — that
  module's registration is explicitly fitted to the 64m `aa` sheet only (its own docstring), a
  different scale and a different, less-precise method (real-world control points through
  `wgs84_to_dcs`, ~9% residual on one axis) than this session's direct MGRS-grid measurement. The
  two should not be conflated; if RC-3 ever needs DCS x/z (it does not, per RC-3's own scope note),
  that is a separate, harder problem already flagged provisional in `registration.py`.

### Unresolved

- **Partly resolved by the long-span follow-up.** The first pass found no clean grid-line match in
  four region/axis combinations (NW vertical, NE horizontal, SE vertical, Centre vertical) within
  the single 8-tile window sampled. The follow-up resolved two of them: Centre-vertical now has a
  clean 22-interval long-span measurement (32.27 m/px), and NE-horizontal was investigated further
  and found to have real signal but an unexplained edge anomaly (see Long-span measurement's
  anomaly note) rather than simply no signal. **NW-vertical and SE-vertical remain unresolved** —
  the best attempts this session reached only 5 and 2 verified intervals respectively, across 4
  candidate anchor columns tried for each, well short of the ≥10-interval target; no obvious reason
  beyond weaker or more obscured grid-line signal in those particular windows. Would likely be
  resolved by trying additional candidate anchor columns/rows beyond the 4 tried per region, or
  widening the local tracking search radius.
- **64m tier grid spacing not independently measured** — the tier uses a different-colored grid
  (not teal at the one sampled location; exact color not pinned down this session) on a
  different-looking chart series, so the 32m tier's color classifier does not transfer directly.
  Needed before RC-B2 is built: re-sample the 64m grid's actual ink color the same way this session
  did for 32m, then repeat the same true-line-then-ticks method.
- **100 km MGRS square ID semantics (e.g. the letter-pair meaning, grid zone 36S/36N boundary
  interactions seen as thick navy diagonal lines in one NW corner tile) were read opportunistically
  but not systematically decoded** — not needed for RC-3's scope (no north alignment, per the
  user's decision), flagged only in case a future milestone wants to label squares.
- **Grid tilt was not quantified** (deliberately — out of scope). If a future milestone needs it,
  the same true-line detector used here already outputs the line's (x, y) crossings at several x
  (or y) positions, from which a tilt angle is a direct linear fit, no new measurement needed.
- **NE-horizontal mosaic-edge anomaly (new, from the long-span follow-up) is unexplained.** Two
  independent anchors near the mosaic's eastern edge (tile rows 3 and 6, both approaching
  x→32768) showed per-step spacing decreasing steadily as the run approached the edge, giving
  whole-span results (34.01 and 32.52 m/px) well outside the rest of this session's measurements.
  Not resolved: could be a genuine print/scan artefact at the original paper sheet's physical edge,
  or the tracker drifting onto a parallel border/frame feature as the true grid signal weakens near
  the edge. Would be resolved by a visual crop of that specific x≈24500–32700, y≈150–250 strip to
  see directly what the tracker followed, or by re-running with an anchor further from the edge and
  checking whether the same decreasing trend appears mid-strip.
