---
name: rc3-harppi-look-compass-body-and-arm-solve-cost
description: raster-chart-viewer's harppi.js H17-H24 batch -- drawCompassBody draws ~9 polygons + creates 3 gradients per instance per frame, solveArmSpotDrag runs a bounded 64-sample-scan-plus-50-bisection numeric solve per pointermove during a Shift-drag -- both O(1)/instance or O(1)/move, not data-scaled, MONITOR not NOW
metadata:
  type: project
---

RC-3 "harppi-look" batch (`raster-chart-viewer/static/harppi.js`, tip `a0af8ed2`) replaced the
compass's old draw (2 line segments + 3 filled circles, no gradients) with a real-compass render
(`drawCompassBody`): ~9 `fillPolygon`/`taperedQuad` calls plus 2 `ctx.createLinearGradient` calls
(metal arm bars) per instance per frame, and `draw()` itself adds one more `ctx.createRadialGradient`
for a metal scale band behind the bow. All counts are fixed per instance (independent of spread,
zoom, tick count) -- more canvas work than before, but still O(1) per instance on the same
per-frame hot path the bow tick list already runs on (see
[[project_rc3_harppi_tick_list_cost_shape]]). Gradient *creation* is cheap; fill cost scales with
painted pixel area, which here is a handful of thin bars and a narrow band, not a large surface.

The same batch replaced closed-form drag math (`swingAngleDeg`, `freeMarkerDrag`,
`freeNeedleDrag`, `hingeDragSpreadPx`) with a part-based hit test (`hitTestHarppiParts`, still
pointerdown-only -- confirmed unchanged from the prior review) and a grab-relative drag model
whose Shift-drag branch (`solveArmSpotDrag`) solves for the spread numerically: a fixed 64-sample
coarse scan over the spread range, then up to 50 bisection refinement steps, each iteration
calling `armSpotLocal` (one `sqrt`, a couple of small `{x,y}` object allocations). Worst case
~114 calls, ~228 short-lived allocations, ~114-228 `sqrt` calls -- **per `pointermove`**, but only
while a Shift-drag on the pen arm or needle arm is actively held, and the counts are constants
(`N=64`, `k<50`), not scaled by instance count, spread, or arm length.

**Verdict: MONITOR, not NOW** for both. Neither scales with anything that grows with use (one
active drag at a time; a handful of tool instances per the plan's own stated scale). The arm-solve
cost is the heaviest per-move computation this batch adds, but a few hundred flops plus ~200
small allocations per move is the same order as OpenSeadragon's own unconditional per-`pointermove`
`Point`/array churn, already accepted as non-credible in `performance-review-snap.md`. If ever
revisited: the compass body only changes shape when `armPx`/marker colour changes and could be
pre-rendered to an offscreen bitmap on those low-frequency events (same shape already on record
for `drawing.js`'s committed-stroke caching); `solveArmSpotDrag`'s scan+bisection has a tractable
closed form (fixed-arm-length circle intersection) if the iteration count ever needs cutting, but
there is no measured cost yet to justify that rewrite.

Full writeup: `plans/rc3-chart-measuring/performance-review-harppi-look.md`.
