---
name: project_rc2_drawing_redraw_cost_shape
description: raster-chart-viewer's drawing.js (RC-2) redraws every stroke's every point on every pan/zoom/draw frame with no committed-geometry caching (still MONITOR, unfixed) — the separate double-fire bug (both "update-viewport" and "animation" registered, doubling cost per frame) was FIXED on RC-3 (RC-B4 point 1, tip 452917fe): only "update-viewport"/"resize" are registered now, in both drawing.js and the new chart-tools.js.
metadata:
  type: project
---

**Update 2026-12-09 (RC-3 performance review, `452917fe`): the double-fire part of this finding is
fixed, the full-redraw part is not.** `drawing.js`'s `viewer.addHandler("animation", redraw)`
registration was removed; only `update-viewport`/`resize` remain (tracked as `RC-B4` point 1,
`plans/rc3-chart-measuring/implementation.md:144-148`). The new `chart-tools.js` (RC-3's tools
overlay) was written correctly from the start — it only ever registered `update-viewport`/`resize`,
never `animation`. **Do not re-flag the double-fire pattern in either file** unless a future diff
reintroduces an `animation` handler alongside `update-viewport` for the same redraw function. The
full-stroke-list/full-point-list redraw cost below is unchanged and still MONITOR, carried forward
to `plans/rc3-chart-measuring/performance-review.md` (now also describing the analogous
full-tool-list redraw in `chart-tools.js`, same shape, new file).

`raster-chart-viewer/static/drawing.js` (RC-2, reviewed at `e85bc767`) wires its single `redraw()`
to `canvas-press`, `canvas-drag`, `update-viewport`, `animation` and `resize` on the OpenSeadragon
viewer. `redraw()` always re-walks the *entire* stroke list and every point in it — `drawStroke()`
calls `ctx.beginPath()`/`lineTo()` per point and one `ctx.stroke()` per stroke, and `toScreen()`
calls `viewport.imageToViewerElementCoordinates()` (a fresh `OpenSeadragon.Point` in, a fresh
`[x,y]` array out) per point, per redraw. There is no offscreen bitmap or cached path for the
strokes that are not changing — every pan/zoom animation frame re-transforms and re-strokes
everything, even strokes drawn minutes ago on a different part of the chart.

**At the task's named stress scale (200 strokes x 300 points = 60,000 points)**, this is
plausibly several milliseconds per redraw on a mid-range tablet — close enough to a 16ms frame
budget to be a credible (not just theoretical) jank risk while panning/zooming, though not
confirmed by profiling (the feature has not yet had its one live acceptance flight,
`#needs-flight` on `RC-2`).

**Confirmed by grepping the vendored `openseadragon/openseadragon.min.js` (4.1.1) directly, not
assumed**: `update-viewport` is raised on every draw tick, and `animation` is raised on that same
tick *in addition*, whenever the tick is actually animating
(`...e.raiseEvent("update-viewport",{})}(e);...i&&e.raiseEvent("animation")`, same
`requestAnimationFrame`-scheduled function). Because `drawing.js` registers `redraw` on **both**
events, every pan/zoom gesture frame triggers `redraw()` **twice**, doubling the full-stroke-list
cost above for a visually identical second paint. This generalizes: **any future code in this
project that listens to more than one OpenSeadragon viewport event for "redraw on change" should
check whether those events can co-fire on the same animation tick** before assuming one listener
registration = one call per frame.

**Verdict was MONITOR, not NOW, for both findings** — proportionality: 200x300 is the review's
stress ceiling, not a typical session; the plan explicitly deferred rendering polish to
[[RC-B3]]; and optimizing before the one live acceptance flight measures actual tablet behaviour
would be tuning against an unverified number. The cheap mitigation, if it's ever needed: bake
committed strokes into an offscreen canvas on `onRelease`/`undoStroke`/`clearStrokes` (low
frequency) and blit that bitmap plus only the active stroke on every hot-path frame — turns
O(all points) into O(one blit) + O(active stroke). The double-fire fix is a one-line handler
dedup (register on only one of `update-viewport`/`animation`, since `animation` implies
`update-viewport` already ran that tick).

**The generalizable lesson**: "redraw everything on every viewport-change event" is the same
"no precomputation / recompute instead of cache" shape this role watches for generally, applied
here to a JS canvas overlay rather than a server pipeline — the fix shape (commit-time bake,
hot-path blit) is the same "precompute on the event that actually changes state, not on every
poll/frame" pattern as [[project_bl11_los_gate_cost_collapsed]] and the cache-sweep finding in
[[project_raster_chart_viewer_cache_sweep_batching]], just on the browser side of this subproject.

Full review: `plans/rc2-chart-drawing/performance-review.md`.
