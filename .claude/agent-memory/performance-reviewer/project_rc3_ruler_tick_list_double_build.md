---
name: project_rc3_ruler_tick_list_double_build
description: raster-chart-viewer's ruler.js draw() calls core.buildTickList() twice with identical arguments (once for tick marks, once for labels) on every redraw frame — cheap NOW fix, reviewed in the RC-3 batch pass (452917fe); negligible at the default spec, real at the validated RULER_MAX_TICKS=4000 upper bound.
metadata:
  type: project
---

`raster-chart-viewer/static/ruler.js`, `factory(...).draw` (lines ~427 and ~440 at `452917fe`)
calls `core.buildTickList(tool.lengthPx, spec.minorTickKm * CHART_PX_PER_KM, spec.majorTickKm *
CHART_PX_PER_KM)` twice per `draw()` call with identical arguments — once to draw the tick marks,
once (inside the `labelHeightPx >= LABEL_MIN_SCREEN_PX` guard) to draw the major-tick labels. Each
call allocates a fresh array of `{offsetPx, major}` objects. `draw()` runs once per ruler instance
on every `update-viewport`/`resize` tick (every pan/zoom animation frame) and on every
`onPointerMoveCapture` while a tool is being dragged — a genuine per-frame hot path, not a one-off.

**Why this is MONITOR-adjacent but got a NOW action anyway**: at the shipped default
(`DEFAULT_RULER_SPEC`, 10 km / 0.5 km minor → 21 tick objects) the doubled cost is a few dozen
small allocations per ruler per frame — not credible at realistic scale by itself, same
proportionality logic as [[project_rc2_drawing_redraw_cost_shape]]. But `RULER_MAX_TICKS = 4000`
is a real, *enforced* validation bound in `rulerSpecFromConfig` (ruler.js ~182-184), not a
hypothetical — a user-edited `tools-config.json` can legitimately request e.g. a 2000 km ruler
with a 0.5 km minor tick (4000 ticks, passes validation) and get 8000 redundant small allocations
and divide/round/compare ops per ruler instance per frame. Because the fix is a pure,
zero-risk extraction (hoist the one `buildTickList()` call above both loops, reuse the array),
there is no reason to defer it to "if it's ever needed" the way the full-list-redraw MONITOR
findings are — cheap + zero-regression-risk + a validated upper bound that actually triggers it
tips this to NOW even though the *typical* case is negligible.

**The generalizable lesson**: when a function is called twice with identical arguments inside the
same hot-path call, in this codebase, calling it out as NOW does not require the *default* scale
to be dangerous — it only requires (a) a validated/enforced config path that reaches a scale where
it matters, and (b) a fix with no behavioural risk. Contrast with
[[project_rc2_drawing_redraw_cost_shape]] and the full-tool-list redraw finding in this same
review, where no such cheap zero-risk extraction exists (the fix there is an architectural
offscreen-bitmap change) — those stayed MONITOR.

Full review: `plans/rc3-chart-measuring/performance-review.md`.
