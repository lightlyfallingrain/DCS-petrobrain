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
- **Overall: mean spacing 313.1 px for 10 km, i.e. ≈31.9 m/px, range across the six region/axis
  measurements 308.0–317.2 px (31.5–32.5 m/px), a spread of ≈3%.** This is close enough to the
  predicted 312.5 px (32 m/px exactly) to **confirm the 32 m/px hypothesis** within normal
  scan/measurement error (sub-pixel line-centroid uncertainty, screen/print registration of the
  original paper chart, antialiasing in the DDS compression) — **evidence:** inferred from the
  reproduced-locally measurements above.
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

Command used throughout: `/home/sg/Code/DCS-petrobrain/raster-chart-viewer/.venv/bin/python
<script>.py` (Pillow 13.0.0 present in that venv; numpy is **not** installed there — everything
above was done with stdlib + Pillow only, per the task's instruction not to install new packages).

### Possible Approaches

For Architect, on turning this into a scale constant for RC-3:

- **A single `SYRIA_32M_METRES_PER_PIXEL = 32.0` constant is well supported** by this session's
  measurement (mean 31.9, range 31.5–32.5, i.e. within ±1.6% of 32 either way) and matches the
  filename's own `32m` prefix. Given the ≈3% regional spread measured is plausibly just
  measurement noise (sub-pixel centroid error, print/scan artefacts) rather than a real projection
  non-uniformity, a flat constant is defensible for RC-3's "ruler" instrument — a paper-chart ruler
  does not correct for scan noise either.
- If more confidence is wanted before shipping: a **second measurement pass with a wider per-region
  search window** (this session used 8 tiles = 8192 px per region; widening to 16 or 24 tiles would
  give more consecutive-line gaps per region, especially for the four axis/region combinations that
  returned no clean match this session — see Unresolved) would tighten the spread estimate without
  new code, only more runtime of the same probe.
- **Do not reuse `world-model/src/raster/registration.py`'s `scale_m=64.0` for Syria 32m** — that
  module's registration is explicitly fitted to the 64m `aa` sheet only (its own docstring), a
  different scale and a different, less-precise method (real-world control points through
  `wgs84_to_dcs`, ~9% residual on one axis) than this session's direct MGRS-grid measurement. The
  two should not be conflated; if RC-3 ever needs DCS x/z (it does not, per RC-3's own scope note),
  that is a separate, harder problem already flagged provisional in `registration.py`.

### Unresolved

- **Four of the ten region/axis combinations (NW vertical, NE horizontal, SE vertical, Centre
  vertical) returned no clean grid-line match within the single 8-tile window sampled** — not a
  contradicting measurement, just no usable signal there (likely the true grid line in that
  specific window is more heavily obscured by terrain/text than in the six that did resolve, or a
  wider window is needed). Would be resolved by widening the search window or sampling a second
  anchor tile row/column per region.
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
