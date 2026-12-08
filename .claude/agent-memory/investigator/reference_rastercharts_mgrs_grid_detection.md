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
