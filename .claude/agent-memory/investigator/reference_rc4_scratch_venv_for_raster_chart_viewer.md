---
name: reference_rc4_scratch_venv_for_raster_chart_viewer
description: raster-chart-viewer's own discovery/mosaic/ddsmip modules decode real RasterCharts tiles in memory with only Pillow -- reusable recipe for any future chart-content recon, and the venv gotcha this session hit
metadata:
  type: reference
---

`raster-chart-viewer/src/raster_chart_viewer/{discovery,mosaic,ddsmip}.py` already does the hard
part of reading a real theatre's `RasterCharts/rasterCharts.zip` -- `discover_terrains(dcs_install)`
finds every terrain's tiers, `tiles_for_label("32m")` + `mosaic.MosaicGrid(keys)` gives the global
(col,row) tile-grid position for every tile (handles both Syria's single-zip and Caucasus's
zip-per-sheet layout transparently), and `ddsmip.decode_mip(data, 0)` decodes a tile's raw DXT5
bytes straight to a Pillow `Image` with no temp file. `discovery.batch_tile_reader()` as a context
manager reuses one open `ZipFile` across many tile reads in one pass (4.1x faster than
`read_tile_bytes` per-entry for a multi-tile decode, per that module's own docstring) -- use it,
not the single-entry reader, whenever decoding more than ~1 tile.

**Gotcha: `raster-chart-viewer/.venv` does not necessarily exist in a fresh worktree** (it did
not in this session's `.claude/worktrees/agent-a9f42ae95a6c7333f`), and no system Python had
Pillow either. Fastest path for a read-only investigation probe (not pipeline code, so this
project's `.venv` policy doesn't apply): a disposable scratch venv
(`python3 -m venv <scratch>/venv && <scratch>/venv/bin/pip install "pillow>=9.1"`), then
`sys.path.insert(0, ".../raster-chart-viewer/src")` before importing the three modules above.
Confirmed working this session (2026-12-10) against the real installed Syria 32m tier, 2.9.32.30490.

Measured 32m/px scale is already pinned (`raster-chart-viewer/research/2026-12-08-chart-scale-
mgrs.md`): 32.000 m/px, both axes, well within 0.3%. The 32x32-tile Syria 32m mosaic (confirmed
this session via `MosaicGrid(tiles32.keys()).tiles_wide/tiles_tall == 32`) spans 1,048,576m per
side.

Full use case: [[project_rc4_chart_fit_stage2a_recon]].
