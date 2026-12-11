### Performance Review

Video game add-on context: this reviews a browser drawing layer over DCS World's own RasterCharts
in the raster chart viewer. Nothing here touches real hardware.

Batch: single stage (RC-2, freehand marker drawing on the 32m tier) · `ca2de19b..e85bc767`

No per-frame budget applies here — `raster-chart-viewer` is a LAN browser tool with no Petrovich
behaviour dependency and no hard real-time constraint (that starts with Petrobrain Runtime). The
standing of relevance here is ordinary browser responsiveness: panning/zooming and drawing should
not visibly stutter on a mid-range tablet. Assessed against the task's named scale: 200 strokes ×
300 points on the 32m tier.

### Findings

#### Full-stroke-list redraw on every pan/zoom/draw frame, no incremental caching
- **Location:** `redraw()` / `drawStroke()` / `toScreen()` (`drawing.js:254-315`), invoked from
  `canvas-press`, `canvas-drag`, `update-viewport`, `animation`, `resize` (`:468-473`).
- **Risk:** Every redraw re-walks *every* stroke's *every* point — `drawStroke` calls
  `ctx.beginPath()`/`lineTo()` per point and one `ctx.stroke()` per stroke — rather than
  compositing already-committed geometry once and only drawing the in-progress stroke. At the
  named scale (200 strokes × 300 points = 60,000 points), one redraw is ~60,000
  `viewport.imageToViewerElementCoordinates()` matrix transforms (each allocating an
  `OpenSeadragon.Point` plus `toScreen`'s own `[x,y]` array) plus 200 separate `ctx.stroke()`
  calls, anti-aliased, at `devicePixelRatio`-scaled resolution. This happens on *every* pan/zoom
  animation frame while strokes already exist on the tier — i.e. it is exactly the "redraw
  everything on every animation event" shape the task asked to check for, and nothing caches the
  committed geometry (bitmap, path object, or dirty-rect) between frames. Canvas 2D path
  operations at this volume (tens of thousands of `lineTo` calls plus `stroke()` rasterization at
  2-3x DPR) are a believable multi-millisecond-per-frame cost on a mid-range tablet SoC — close
  enough to a 16ms frame budget that it could show as stutter while panning once a session has
  accumulated this many strokes, though not before.
- **Action:** MONITOR. Not NOW: this is Stage 1's deliberate first cut (the plan explicitly defers
  "look and handling" polish to [[RC-B3]]), 200×300 is the task's stress ceiling rather than a
  typical annotation session, and the feature has not yet had its one live acceptance flight
  (`#needs-flight` on `RC-2`) to confirm whether this is visible at all on the real tablet. Acting
  before that measurement would be optimizing against an unverified number.
- **Mitigation (if it ever is NOW):** Bake committed strokes into an offscreen canvas/bitmap once,
  on `onRelease`/`undoStroke`/`clearStrokes` (i.e. only on the actual stroke-list mutation, which
  is low-frequency), and on every pan/zoom/draw frame just blit that bitmap plus draw only the
  *active* in-progress stroke's new segment. That turns the hot-path cost from O(total points
  across all strokes) into O(one blit) + O(active stroke's own points) — precomputation over
  per-frame recomputation, per the project's standing preference. The trigger to act: live tablet
  acceptance testing shows visible pan/zoom stutter with a realistic number of strokes drawn, or a
  session is observed accumulating well beyond a few dozen strokes in practice.

#### `update-viewport` and `animation` both fire on the same requestAnimationFrame tick while animating
- **Location:** handler registration (`drawing.js:471-472`); confirmed against the vendored
  `openseadragon.min.js`'s internal update loop, which raises `update-viewport` on every draw tick
  and additionally raises `animation` on the same tick whenever that tick `is`-animating
  (`i&&e.raiseEvent("animation")` immediately after the `update-viewport` raise, inside the same
  `requestAnimationFrame`-scheduled function).
- **Risk:** Both events are wired straight to `redraw()`, so during every pan/zoom gesture (the
  task's named hot path) `redraw()` runs **twice** per rendered frame, doubling the full-stroke-list
  cost from the finding above for no behavioural benefit — the second call repaints an identical
  frame. At realistic stroke counts this is sub-millisecond and invisible; at the 200×300 ceiling
  it doubles an already-borderline per-frame cost.
- **Action:** MONITOR — real and cheaply fixable, but not independently "noticeably janky" at
  today's scale, so not required now. The guidance to be proportionate (only block on what would
  actually be janky in realistic use) applies directly here.
- **Mitigation:** Register `redraw` on only one of the two events (`animation` already implies
  `update-viewport` ran this tick) or guard with a per-tick "already drawn" flag. One line, zero
  behaviour risk, worth doing opportunistically whenever `drawing.js` is next touched.

#### sessionStorage writes correctly batched to stroke end — no finding
- `saveStrokes()` fires only from `onRelease`, `undoStroke`'s button handler, and `clearStrokes`'s
  button handler (`drawing.js:394-401`, `:441-444`, `:456-459`) — never from `onDrag`. This matches
  the "prefer batching" / "no work at the wrong frequency" requirements directly; the one
  `JSON.stringify` over the full stroke list per save is O(total points) but runs at most once per
  stroke, not once per pointer move, so it is not a hot-path cost even at the 200×300 ceiling.

#### Point thinning doubles as the drag-time redraw throttle — no finding
- `appendPoint`'s 2-screen-px minimum distance (`drawing.js:75-88`, `POINT_THIN_SCREEN_PX`) means
  `onDrag` only calls `redraw()` when a point actually clears thinning (`:388`) — there is no
  explicit `requestAnimationFrame` coalescing for `canvas-drag`, but the thinning distance
  functions as an equivalent throttle tied to pointer travel rather than wall-clock time, which is
  an acceptable substitute at this feature's scale. A very high-report-rate pointer moving quickly
  could still exceed one redraw per rendered frame, but each such redraw is also doing real
  (thinned) work, not pure waste, so this is not flagged as a separate risk from the finding above.

#### Canvas resize work runs unconditionally inside `redraw()` — no finding
- `resizeCanvas()` (`drawing.js:238-252`) is called at the top of every `redraw()`, not only from
  the `resize` handler, and calls `getBoundingClientRect()` every time. This is a potential forced
  layout read on every frame, but nothing else in this code path writes to the DOM between frames,
  so the browser serves the cached layout box; it only becomes real cost if some other synchronous
  DOM write is interleaved, which is not the case here. Worth knowing if `drawing.js` ever grows a
  per-frame DOM write elsewhere, not a risk today.

### Verdict
APPROVED — MONITOR
