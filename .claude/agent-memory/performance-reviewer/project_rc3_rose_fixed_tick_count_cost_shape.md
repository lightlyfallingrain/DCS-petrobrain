---
name: project_rc3_rose_fixed_tick_count_cost_shape
description: raster-chart-viewer's rose.js (RC-3 compass rose, R2-R5) draw() strokes up to 360 ticks and up to 36 fillText labels per instance per frame, same cost class as ruler/harppi tick lists but NOT configurable upward (tools-config.json's roses[0] only sets radius_km/label_size_km, never the tick/label count) -- narrower risk than [[project_rc3_ruler_tick_list_double_build]] / [[project_rc3_harppi_tick_list_cost_shape]]. MONITOR, not NOW.
metadata:
  type: project
---

`raster-chart-viewer/static/rose.js` `factory(...).draw` (rose.js:233-313) runs once per rose
instance on every `update-viewport`/`resize` redraw tick. It walks the fixed 360-entry
`ROSE_TICKS` array (one `beginPath`/`stroke` per visible tick, not batched into one path per
kind) and draws up to 36 `fillText` labels (one `ctx.font` reassignment each).

**Why this is weaker than the ruler/harppi tick-list findings already on record**: those tools'
tick counts scale with a user-configurable spec (`RULER_MAX_TICKS`/`HARPPI_MAX_TICKS` = 4000,
reachable via `tools-config.json`). The rose's tick/label counts are fixed at 360/36 regardless
of config — `roseSpecFromConfig` only validates `radius_km` and `label_size_km`, neither of which
touches the tick or label count. So this cost cannot grow with user configuration the way the
ruler's or harppi's can.

**Why to check this again before closing it out**: if a future stage makes the rose's tick
density configurable (e.g. a `tick_step_deg` config field), re-open this as a scalable risk and
apply the same batched-path / cached-`screenPxPerChartPx()` mitigation already on record for the
ruler (`performance-review.md`) and this file
(`plans/rc3-chart-measuring/performance-review-compass-rose.md`).

Full writeup: `plans/rc3-chart-measuring/performance-review-compass-rose.md`.
