---
name: project_rc3_snap_stage_cost_shape
description: raster-chart-viewer's marker-snap-to-ruler-edge stage (snap-spec.md, tip 4991226d) adds only pointerdown-gated O(tool-count) lookups and O(1) per-pointermove work — no new full-dataset iteration, no new allocation class, no extra redraw() call. APPROVED — MONITOR, no NOW items.
metadata:
  type: project
---

`static/chart-tools.js`'s `findNearestSnapEdge`/`pickNearestEdge` and `static/ruler.js`'s
`snapEdge()` are reachable **only from `pointerdown`** (`chart-tools.js`'s
`onPointerDownCapture`'s body-zone carve-out, and `drawing.js`'s `onPress`) — confirmed by
grepping `findNearestSnapEdge`/`advanceSnap`/`snapEdge` across every `static/*.js` file: none of
them appear inside `onPointerMoveCapture`/`onDrag`/`redraw`. This is a one-time O(number of tool
instances) lookup per stroke start, not a per-frame cost — same proportionality bound as the
pre-existing full-tool-list redraw ([[project_rc2_drawing_redraw_cost_shape]]): the plan's own
"a handful of rulers at most" scale assumption covers it.

The per-`pointermove` addition (`drawing.js`'s `onDrag`, `state.snap.snapped` branch:
`advanceSnap` + `setSnappedEndpoint`) is strictly O(1) — no loop over tools or points,
`setSnappedEndpoint` caps the stroke's `points` array at length 2 while snapped (verified by
reading it, not assumed: it pushes once then only overwrites index 1 thereafter). It allocates two
small objects/one array per move, the same order as the per-move allocation OpenSeadragon's own
`viewerElementToImageCoordinates` already produces unconditionally on every `pointermove` in this
file — not a new allocation *class*, just more of the same churn already inherent to this event
path. It calls `redraw()` exactly once per move, same as the freehand branch it swaps for — no
doubling introduced.

**The generalizable lesson**: when a new interactive feature's state machine lives entirely on
`pointerdown`/`pointerup` (discrete, low-frequency) with only O(1) work added to the existing
`pointermove` hot path, the right verdict is APPROVED/MONITOR with no NOW item even when the
discrete-event lookup itself is O(N over a mutable list) — the frequency gate is what matters, not
the big-O alone. Contrast with [[project_rc3_ruler_tick_list_double_build]], where the *cheapness*
of the fix (not the credibility of the risk) is what tipped a negligible-at-default-scale finding
to NOW anyway.

Full review: `plans/rc3-chart-measuring/performance-review-snap.md`.
