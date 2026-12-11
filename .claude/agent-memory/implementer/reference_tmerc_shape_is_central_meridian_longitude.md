---
name: reference_tmerc_shape_is_central_meridian_longitude
description: raster-chart-viewer's ProjectionModel.shape for a tmerc model is the central meridian LONGITUDE, not latitude -- synthetic test coordinates far from it pick up large px<->latlon round-trip error
type: reference
---

`raster_chart_viewer.chartfit_solve.ProjectionModel.shape`, for a `tmerc` (transverse Mercator)
model, holds the **longitude of the central meridian** the projection is built around, not a
latitude. Confirmed by reading `px_to_latlon`/`latlon_to_px`'s own use of it, not inferred.

**Why this matters for tests in `paper_sheets.py`:** `_edge_sample(edge, ctrl, base_model)`
recovers a control's parameter `t` along its edge via `base_model.px_to_latlon`, which is only an
approximation. That approximation degrades to hundreds of px of error once the cell under test is
more than a couple of degrees from `shape`, and gets worse again with a large synthetic jog. Several
Stage 2.4b tests (`hq-chart-layers`) originally written with cell coordinates in the 60-71° range
produced confusing multi-hundred-metre "distortion" that looked like a logic bug but was purely
this round-trip's own approximation error.

**How to apply:** any new synthetic test in `test_paper_sheets.py` (or similar) that exercises
`_edge_sample`/`fit_cells`/`CellModel` should pick cell coordinates near the real survey's own
`shape` (36° for the Syria chart's TM model used in these tests) and keep synthetic jogs modest
(tens of metres, not hundreds), unless the test is specifically about this round-trip's own
degradation. Picking coordinates far from `shape` without a reason will produce spurious failures
that are not the bug the test is meant to catch.
