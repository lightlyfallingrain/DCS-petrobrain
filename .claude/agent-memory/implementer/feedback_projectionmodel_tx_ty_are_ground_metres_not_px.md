---
name: projectionmodel-tx-ty-are-ground-metres-not-px
description: raster-chart-viewer ProjectionModel tx/ty offsets are ground metres of the tmerc/lcc projection, not chart px -- a test fixture meaning "N px" must divide by metres-per-px first
metadata:
  type: feedback
---

In `raster-chart-viewer/src/raster_chart_viewer/chartfit_solve.py`, `ProjectionModel.tx`/`ty` are
translation offsets in the **projected coordinate's own ground units** (metres, for `tmerc`/`lcc`),
not chart pixels. `latlon_to_px` divides `(x - tx)` by `m11` (and similar for `ty`/`m22`) before
scaling by `1000.0` to get px -- so a `tx` offset of `N` only moves the resulting px position by
`N / m11 * 1000.0`.

**Why this bit me:** writing a synthetic test fixture for a "10 px jog" between two sheets, I built
`_model(dtx=10.0)` expecting a direct 10 px shift. With this subproject's own test convention
`m11=32000.0` (matching the real chart's `_METRES_PER_PX = 32.0`), `dtx=10.0` actually produced a
shift of `10.0 / 32000.0 * 1000.0 = 0.3125` px -- two orders of magnitude too small. The test did
not fail loudly: because both of two anchors I was placing at the "jogged" crossing ended up well
inside the tolerance of both candidate cells, one `assert` quietly passed for the wrong reason (an
attribution dict keyed by corner, "latest wins", picked whichever anchor was processed last) while
a *different* assertion in a companion test caught the real problem. The fix was `dtx = N_px *
metres_per_px` (e.g. `dtx=320.0` for a true 10 px jog at 32 m/px).

**How to apply:** whenever building a `ProjectionModel` fixture in this subproject and the intent is
"shift the printed position by N px," compute the `tx`/`ty` argument as `N * metres_per_px` (or
`N / 1000.0 * m11` directly), never pass N unmodified. If a synthetic jog/offset test's own
assertions all pass without first checking the actual px delta between the two models at the point
under test (e.g. `model_a.latlon_to_px(lat, lon)` vs `model_b.latlon_to_px(lat, lon)`), that is a
sign the fixture's offset units were never verified -- print the delta once while writing the test.
