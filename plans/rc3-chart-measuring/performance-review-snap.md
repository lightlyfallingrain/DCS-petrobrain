### Performance Review

Batch: RC-3 snap stage (marker-snap-to-ruler-edge, `snap-spec.md`) · `main` (`5e51e89d`)..`4991226d`

No hard real-time budget applies here — this is a browser UI tool (OpenSeadragon viewer), not
Petrobrain Runtime. The bar carried over from the prior RC-3 pass: no visible jank on a desktop
browser or tablet while panning, zooming, dragging a tool, or drawing — roughly a 16 ms/frame
budget during an animating gesture, not a hard constraint.

### Findings

#### Pointerdown snap-edge lookup across all tool instances
- **Location:** `raster-chart-viewer/static/chart-tools.js` `findNearestSnapEdge` (new,
  `onPointerDownCapture`'s body-zone carve-out calls it once per qualifying press) and
  `raster-chart-viewer/static/drawing.js` `onPress` (calls `options.findNearestSnapEdge(imagePoint)`
  once per press when the hook is wired, which it always is from `index.html`).
- **Cost shape:** `findNearestSnapEdge` does one `tools.forEach` over every registered tool
  instance, calling each enabled instance's own `snapEdge()` (ruler.js: one `engravedEdgeLine`
  projection — two `toScreen` calls plus trig — and one `snapDistancesForWidth` multiply, no
  allocation beyond the returned small object), then `pickNearestEdge` does one more linear pass
  over the resulting candidate list doing a `projectPointOnSegment` + distance check per candidate.
  So the whole lookup is O(number of tool instances), twice over (once in each module, in the one
  case a press lands on a tool's own body zone while a marker is selected) or once (every other
  press, the common case — a press on open chart never reaches the `chart-tools.js` call at all,
  `findHit` returns null first).
- **Risk assessed, not credible:** this only runs on `pointerdown` — once per stroke start, not
  per frame and not per `pointermove`. Confirmed by grep (`findNearestSnapEdge`/`advanceSnap`/
  `snapEdge` appear only inside `onPress`/`onPointerDownCapture`, never inside
  `onPointerMoveCapture`/`onDrag`). The plan's own stated scale ("a handful of rulers at most",
  `plan.md`'s Risks section, carried into the prior RC-3 review's MONITOR verdict for the
  structurally identical full-tool-list redraw) bounds the instance count the same way here — a
  one-time O(handful) lookup on a discrete user action is not a budget risk at any realistic
  instance count a hand-added-and-removed tool list (U22) would reach.
- **Action:** MONITOR — same proportionality argument already on record for the full-tool-list
  redraw in `plans/rc3-chart-measuring/performance-review.md`. Revisit only if live use shows many
  dozens of tool instances, which U22's own "added/removed by hand" model makes unlikely.
- **Mitigation if it is ever needed:** none required now; if instance counts ever grow large, the
  existing `tools` array is already the single place to add a spatial index (a simple bounding-box
  pre-filter before the `projectPointOnSegment` distance check) — not needed at today's scale.

#### Per-pointermove snap advance and endpoint replacement
- **Location:** `raster-chart-viewer/static/drawing.js` `onDrag`'s new `state.snap.snapped`
  branch — calls `advanceSnap(state.snap, point)` then `setSnappedEndpoint(state.activeStroke,
  advanced.point)`, then `redraw()`.
- **Cost shape:** `advanceSnap` is O(1): one `projectPointOnSegment` (a handful of multiplies,
  one `Math.sqrt`) and one `distanceBetweenPoints` call, no loop over tools or points.
  `setSnappedEndpoint` either pushes or overwrites index 1 of a 2-element array — O(1), and the
  stroke's `points` array is capped at length 2 for as long as the stroke stays snapped (confirmed
  by reading `setSnappedEndpoint`: it never grows past two entries while snapped). This replaces,
  on this one per-move path, what the freehand path's `appendPoint`/point-thinning would otherwise
  have done — a straight swap of one O(1) operation for another, not an addition on top of it.
- **Allocation:** `advanceSnap`/`projectPointOnSegment` allocate two small objects and one
  two-element array per call (`{point: [...], clamped}` and the outer `{state, point}` wrapper).
  This is the same order of per-move allocation OpenSeadragon's own
  `viewerElementToImageCoordinates` call already produces unconditionally on every `pointermove`
  in this file (a fresh `OpenSeadragon.Point` plus a fresh `[x, y]` array), already accepted as
  non-credible in the prior RC-3 review ("no per-event array/loop work" finding, `wheel-pan.js`,
  same reasoning applies here) — not a new class of cost, just more of the same small-object churn
  already inherent to this event path.
- **Redraw:** the snapped branch calls `redraw()` exactly once per move, same as the pre-existing
  freehand branch — no doubling, no extra `redraw()` call introduced.
- **Risk assessed, not credible:** O(1) work plus the existing single `redraw()` call per move, at
  normal pointer-event rates (not thousands of points/sec). The inherited full-stroke/full-tool
  redraw cost `redraw()` itself pays is unchanged in shape from the prior pass's MONITOR finding —
  this stage adds no new full-dataset iteration to it.
- **Action:** APPROVED, no monitoring needed beyond what the prior pass's redraw-cost MONITOR
  already covers — this stage's own addition on the per-move path is strictly O(1).

### Also checked, no credible risk found

- **No new full-dataset iteration on any per-frame path.** `findNearestSnapEdge`/`pickNearestEdge`
  are reachable only from `pointerdown` (verified by grep across `static/*.js`), never from
  `onPointerMoveCapture`/`onDrag`/`redraw`. The pre-existing full-tool-list/full-stroke-list redraw
  cost (MONITOR in `performance-review.md`) is untouched in shape by this stage.
- **`setSnappedEndpoint` cannot cause unbounded array growth.** Read directly: it pushes once (to
  reach length 2) then only ever overwrites index 1 for the remainder of a snapped stroke — the
  "stroke stays at exactly two points while snapped" design (S3's literal wording) is actually
  enforced by the code, not just stated in the plan notes.
- **`snapEdge()`'s own per-call cost (ruler.js)** is a few trig/arithmetic operations and one
  small object allocation — called only from `findNearestSnapEdge`, i.e. only on pointerdown, not
  per frame. Not a credible risk at any realistic call rate.
- **The circular-dependency forward declaration (`var drawingController;` in `index.html`)** is a
  one-time page-load wiring pattern, not a runtime cost — out of this review's scope (correctness
  pattern, not a hot path).

### Verdict
APPROVED — MONITOR

No NOW items. Both new hot-path touches this stage adds are either gated to a discrete,
low-frequency event (`pointerdown`, once per stroke start — the snap-edge lookup) or strictly O(1)
with no new allocation class and no added `redraw()` call (the per-move snap advance). The
pre-existing full-tool-list/full-stroke-list redraw cost this stage's `redraw()` calls still pay
remains the one standing MONITOR item, carried forward unchanged from
`plans/rc3-chart-measuring/performance-review.md` — this stage neither worsens nor resolves it.
