---
name: rc3-harppi-tick-list-cost-shape
description: raster-chart-viewer's harppi.js (RC-3 harppi stage) draw() rebuilds its bow tick list every redraw frame via quadrantTickList, up to the validated HARPPI_MAX_TICKS=4000 -- built correctly once per draw (not the ruler's old double-build bug), MONITOR not NOW
metadata:
  type: project
---

RC-3 harppi stage (`raster-chart-viewer/static/harppi.js`, tip `1ed3f9e1`) adds a drawing-compass
chart tool whose `draw()` calls `core.quadrantTickList(armPx, maxSpreadPx, minorTickPx,
majorTickPx)` once per `draw()` call, once per harppi instance, on every `chart-tools.js redraw()`
frame (the same per-frame hot path the ruler's own tick list already runs on, see
[[project_rc3_ruler_tick_list_double_build]]).

Unlike the ruler's own (now-fixed) defect, the array itself is built exactly **once** per `draw()`
-- no duplicate allocation. But `draw()` then walks the resulting array two more times inside
itself (a `minorGapPx` screen-spacing scan, then the label/stroke `forEach`), so there are three
O(n) passes total per frame per instance where the ruler's own tick list pays one pass. At the
shipped default (40 km max spread / 0.5 km minor tick -> 80 ticks) this is trivial. It becomes real
only at the validated upper bound `harppiSpecFromConfig` actually enforces --
`HARPPI_MAX_TICKS = 4000`, same enforced-not-hypothetical status as the ruler's
`RULER_MAX_TICKS = 4000`.

**Verdict: MONITOR, not NOW** -- same proportionality call made twice already for the
structurally identical ruler case (`performance-review.md`, `performance-review-snap.md`). The
array depends only on `spec` (fixed between `setConfig` calls), so the cheap fix-if-ever-needed is
caching it keyed on `(armPx, maxSpreadPx, minorTickPx, majorTickPx)` and rebuilding only in
`setConfig` -- not during review-time on this stage, since the plan's own stated scale ("a handful
of tool instances") never reaches the validated 4000-tick ceiling at default config.

Also confirmed while reviewing this stage: `chart-tools.js`'s `findHit`/hit-testing is still
reachable only from `onPointerDownCapture` (no hover/move-triggered hit-test was added for the
harppi's four hit zones), and the marker-end drag's external-stroke drawing
(`drawing.js beginExternalStroke/extendExternalStroke/endExternalStroke`) reuses the existing
no-point-thinning, one-append-per-pointermove pacing a hand-drawn freehand stroke already has --
neither is a new cost class, both are new routes to already-assessed costs
([[project_rc2_drawing_redraw_cost_shape]]).
