---
name: reference_rastercharts_mgrs_grid_detection
description: How to find and measure the printed MGRS/UTM grid lines on decoded RasterCharts tiles — color signature, and why naive full-image color scans fail.
metadata:
  type: reference
---

For RC-3 (2026-12-08, `raster-chart-viewer/research/2026-12-08-chart-scale-mgrs.md`), measuring
the Syria 32m tier's printed MGRS grid against its known 10 km spacing to confirm m/px. Useful for
any future chart-scale/calibration work on RasterCharts, any terrain.

**The chart prints two overprinted grids in different colors — don't assume "the grid" is one
thing.** A black lat/lon degree graticule (own tick comb, labelled e.g. `35N`/`36E`) and a
separate teal/cyan UTM/MGRS grid (two-letter 100 km square IDs printed in the same teal ink, e.g.
`TG`, `FR`, `GQ`). The user's "light blue" description meant the teal one. **Sample the color
directly off a visually-confirmed grid-line pixel before writing any classifier** — don't guess a
plausible-sounding RGB range. Confirmed teal signature on the 32m (JOG-A-style) tier: roughly
`(g - r > 20) and (b - r > 10) and (g > 70) and (abs(g - b) < 45) and (r < 160)` — G≈B, both well
above R, clearly darker/less saturated than the chart's pastel water fill (`r<160` excludes water,
which runs ~(170,213,244)). **The 64m (ONC-style) tier uses a visually different grid color** (not
confirmed exactly — looked more blue/black, not teal, in one quick sample) — the 32m classifier
does not transfer across tiers; re-sample per tier/series.

**A full-image color scan on this classifier is swamped by false positives**: forest/landcover
green, hydrography (wadis, lakes — note some are drawn with a dotted/dashed teal texture that
matches the same loose color test), and dashed political-boundary lines all partially match.
**Two-stage detection works**: (1) find the *true* grid line as the row/column whose matching
pixels **span almost the entire strip width/height** (a straight line crosses everything; terrain
and hydrography features don't), then (2) search only a narrow (~±20px) band around that true line
for a periodic tick/crossing pattern. Verify any automated hit against a full-resolution
(un-resized!) crop before trusting it — resizing/blurring a wide strip for quick viewing hides the
1-2px-wide grid lines entirely (learned the hard way: an 8x-horizontally-compressed overview looked
grid-line-free even where a clean line existed).

**The grid is a full 10 km line network, not "100 km major + 10 km tick marks"** — every line
drawn is the same visual weight; 100 km MGRS square boundaries are identifiable only semantically
(the two-letter square ID changes across them), not by line boldness. Relevant to any future
calibration-drawing feature: target *any* teal grid line, don't hunt for a bolder one.

See also [[project_m2_rastercharts]] for the general RasterCharts recon (DDS format, tile math,
the separate x/z↔DCS registration problem, which is unrelated to this pixel-scale measurement).

**Update (2026-12-08, long-span follow-up): for spans over ~1000px, track tick-to-tick with a
local prior, don't scan a fixed band or build a continuous trace.** Over a long strip the teal line
**drifts** in the cross-axis (observed ~0.06 px drift per px of travel here — the printed UTM grid
is tilted a few degrees against the pixel grid), so a single fixed detection band loses the line,
and a continuous whole-strip histogram/trace still picks up false ticks from noisy terrain
zones partway along (both tried and abandoned). **What worked**: start from one already-confirmed
crossing, then step one interval at a time — predict the next crossing as `previous_position +
last_measured_spacing`, re-track the line's cross-axis position at that predicted x/y in small
increments (follows the drift instead of assuming a straight line), refine to a sub-pixel weighted
centroid in a small (±20px) local window, and update the spacing estimate from what was just
measured before taking the next step. Each step only ever disambiguates one small window using a
strong prior, which is what made it robust where whole-strip approaches weren't. Print every
step's position/spacing — an early-warning sign of latching onto the wrong feature is one step's
jump being far larger than the rest of the run's (seen directly: one region's vertical run showed
±50-100px steps vs. a few px everywhere else, and was flagged low-confidence rather than trusted).
**Clamp every pixel index to the strip's actual width/height** — a prediction can legitimately land
at or past the strip edge near an edge anchor, and an unclamped version throws `IndexError` there
rather than terminating the run cleanly.

**A run's endpoint approaching the mosaic's own outer edge can show a real-looking but spurious
trend.** Two independent anchors near the Syria 32m mosaic's eastern edge (x→32768) both showed
per-step spacing decreasing steadily as the run approached that edge, each giving a whole-span
m/px far outside every other region's result (34.0 and 32.5 vs. 31.5–32.6 elsewhere). Unresolved
whether this is a genuine print/scan artefact at the original paper sheet's physical edge or the
tracker drifting onto a parallel border/frame feature as the true grid signal weakens — but either
way, **a long-span run ending very close to a mosaic's hard edge needs a visual crop check before
its number is trusted**, since this failure mode produces a plausible-looking monotonic trend
rather than an obvious broken measurement.
