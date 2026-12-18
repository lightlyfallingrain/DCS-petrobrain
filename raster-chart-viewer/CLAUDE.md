# Raster chart viewer

Independent LAN chart reference service, not a crew-behaviour input. Read-only installed DCS RasterCharts; on-demand tiles, no bulk extraction.

## Constraints
- Runtime imports no other subproject. Offline fit tools may use dcs_coords, pyproj and numpy.
- Never commit DCS imagery or decoded tiles; use synthetic DDS fixtures. Accepted numeric fits are committed in `fits/`; calibration state and clicks remain local.
- Fit per geographic cell/piece, not per paper sheet. Validate against printed graticule and independent user navaid taps; see CHART_FIT.md. Never use airfield/runway positions as independent calibration checks or guess absent fits.
- Keep bounded shared cache and explicit mission-scoped sheet/layer state. Preserve client-minted IDs, revision-aware multi-device edits and layer-specific undo.
- Use existing Pillow and vendored OpenSeadragon; no new web framework or tile server.
- Preserve runtime port 7801 unless explicitly changed; Piper uses 7800.

## Commands
From repository root:
- `.claude/scripts/subproject-checks.sh raster-chart-viewer --verify`
- `.claude/scripts/fast-tests.sh --full raster-chart-viewer`
- `node --test raster-chart-viewer/tests/js/*.test.mjs`
- `node --check` changed JavaScript.

Live viewer acceptance complements synthetic tile, API, fit and drawing tests. Inspect rendered chart overlays, not only aggregate metrics.

## References
`README.md`, `CHART_FIT.md`, `src/raster_chart_viewer/`, `static/`, `tools/fit_chart.py`, research and ROADMAP entries.
