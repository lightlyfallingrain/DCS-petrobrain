### Performance Review

Batch: RC-3 harppi stage (drawing compass: needle/marker/hinge/pivot zones, bow scale, H1-H16;
Shift-rotate on the ruler body U31/H16; tools-config.json comment stripping U29) ·
`main` (`bba6596e`)..`1ed3f9e1`

No hard real-time budget applies here — this is a browser UI tool (OpenSeadragon viewer), not
Petrobrain Runtime. The bar carried over from the two prior RC-3 passes
(`performance-review.md`, `performance-review-snap.md`): no visible jank on a desktop browser or
tablet while panning, zooming, dragging a tool, or drawing — roughly a 16 ms/frame budget during
an animating gesture, not a hard constraint. Scope: single user, LAN, a handful of tool
instances (plan.md's own stated scale assumption, unchanged by this stage).

### Findings

#### harppi.js `draw()` rebuilds its tick list every redraw frame, up to `HARPPI_MAX_TICKS=4000`
- **Location:** `raster-chart-viewer/static/harppi.js` `draw()` (~line 1234, `core.quadrantTickList(...)`)
  and `quadrantTickList` itself (~line 852).
- **Risk:** `draw()` runs once per harppi instance on every `update-viewport`/`resize` tick
  (chart-tools.js's `redraw()` — the same per-frame hot path the two prior RC-3 reviews already
  established for the ruler). `quadrantTickList` is called fresh every frame rather than cached,
  and for every tick it also walks the resulting array twice more inside `draw()` (the
  `minorGapPx` screen-spacing loop, then the label/stroke `forEach`) — three O(n) passes total
  where the ruler's own (already-reviewed) tick list pays one. At the shipped default (40 km max
  spread / 0.5 km minor tick → 80 ticks) this is trivial: a few hundred cheap arithmetic ops
  (including one `Math.asin` per tick) per harppi instance per frame. It becomes a real, non-
  theoretical cost only at the *validated* upper bound `harppiSpecFromConfig` actually accepts —
  `HARPPI_MAX_TICKS = 4000` is an enforced ceiling, not a "nobody would configure that" number,
  the same status the ruler's `RULER_MAX_TICKS=4000` already has on record. Unlike the ruler's own
  now-fixed defect, this is **not a duplicate-build bug** — `quadrantTickList` itself is called
  exactly once per `draw()` (the array is built once, not twice), so there is no redundant
  *allocation*; the two extra passes only re-read fields already on the built objects, which is far
  cheaper than the ruler's old double-allocate-and-recompute shape.
- **Action:** MONITOR — same proportionality call the prior two RC-3 passes already made for the
  structurally identical ruler tick list and the full-tool-list redraw: real at the validated
  upper edge of `tools-config.json`, not at the plan's own stated scale ("a handful of tool
  instances" at default spec). Nothing here regresses the standing MONITOR; it extends the same
  cost class to a second, slightly heavier tool kind sharing the one redraw loop.
- **Mitigation if it is ever needed:** `quadrantTickList`'s result depends only on `spec` (via
  `armPx`, `maxSpreadPx`, tick steps) — all fixed between `setConfig` calls. Cache it keyed on
  those four values (recompute in `setConfig`, or lazily on first use after they change) instead of
  rebuilding it on every animation frame; this is the same precomputation already on record as the
  fix-if-needed for the ruler's own tick list.

#### chart-tools.js's generalised Shift-rotate/move dispatch and `handleDrag(zone, point, mods)`
- **Location:** `raster-chart-viewer/static/chart-tools.js` `onPointerMoveCapture` (~lines 90-144 of
  the diff: the new `canShiftDrag`/`g.shiftState` branch ahead of the existing `move`/`handle`
  branches) and the widened `handleDrag` result handling (`result.center`/`angleDeg`/`lengthPx`
  each now individually optional).
- **Cost shape:** two extra `typeof` checks and a boolean/property read per `pointermove` while a
  body or handle gesture is active; the widened result handling replaces two unconditional field
  writes with three `isFiniteNumber`-guarded ones. No new loop, no new allocation class beyond the
  one small `{center, angleDeg, lengthPx}`-shaped object `handleDrag`/`shiftDrag` already returned
  before this stage.
- **Risk assessed, not credible:** this only adds O(1) work to a path that already ran on every
  `pointermove` during an active drag — not a new per-frame iteration, not a new per-event
  allocation class, and gated behind the same drag-in-progress condition the pre-existing
  `move`/`rotate` dispatch already required.
- **Action:** APPROVED, no monitoring needed beyond what the standing full-tool-list redraw
  MONITOR already covers.

#### harppi's marker-end drag draws into drawing.js's external-stroke interface per pointermove
- **Location:** `raster-chart-viewer/static/harppi.js` `handleDrag`'s `zone.part === "marker"`
  branch (calls `options.extendStroke`/`beginStroke`/`endStroke`, i.e. `drawing.js`'s
  `extendExternalStroke`/`beginExternalStroke`/`endExternalStroke`).
- **Cost shape:** one `appendPoint` call per `pointermove` while the marker is being dragged with a
  stroke open, explicitly *without* point-thinning (`drawing.js`'s own comment: "the caller already
  paces the points it sends to one per real pointer-move event, same as a pointer-driven stroke") —
  the same pacing a hand-drawn freehand stroke already has. One `redraw()` per move, not doubled.
- **Risk assessed, not credible:** this is a new *path* to an already-assessed cost (the pre-
  existing full-stroke-list redraw, MONITOR since the RC-2 review,
  `project_rc2_drawing_redraw_cost_shape` in agent memory), not a new cost class. A harppi-drawn
  arc accumulates points at the same rate a hand-drawn freehand stroke already does.
- **Action:** APPROVED, no monitoring needed beyond the standing drawing.js redraw-cost MONITOR,
  which this does not worsen in shape.

#### ruler.js's new `rulerDimensionsPx(spec)` helper, called from `hitTest`/`handleDrag`/`shiftDragStart`/`snapEdge`/`draw`
- **Location:** `raster-chart-viewer/static/ruler.js` `rulerDimensionsPx` (~line 1486) and its five
  call sites.
- **Cost shape:** one small object literal (6 numeric fields, each one multiply) per call. `draw()`
  calls it exactly once per `draw()` invocation and reuses the result for every dimension it needs
  (width, tick heights, label height, handle radius) — confirmed by reading the code; this does
  **not** reintroduce the double-build shape the ruler's prior performance review fixed for
  `buildTickList`. `hitTest`/`handleDrag`/`shiftDragStart`/`snapEdge` each call it once per their
  own event (`pointerdown` for `hitTest`/`snapEdge`, once per `pointermove` during an active handle
  drag for `handleDrag`, once at drag start for `shiftDragStart`) — the same per-event rate those
  calls already ran at before this stage.
- **Risk assessed, not credible:** trivial allocation, same order as the per-move allocations
  already accepted in both prior RC-3 reviews (OpenSeadragon's own `Point`/array churn on every
  `pointermove`).
- **Action:** APPROVED, no monitoring needed.

### Also checked, no credible risk found

- **`config-comments.js`'s `stripJsonComments`** runs exactly once, inside the `fetch("tools-
  config.json")` promise chain in `index.html` (confirmed by reading the call site — it is not
  invoked anywhere else), on page load only. A single linear pass over a small config file. Not a
  hot path, matches the task's own framing.
- **`drawing.js`'s `onKeyDown` Cmd-Z/Ctrl-Z handler** is a refactor (the pre-existing click-handler
  body extracted into `undoLastStroke`, now shared by the button and the new keydown branch), not a
  new cost shape — gated by modifier/typing-target checks and fires only on an actual `keydown`
  event (user-paced, not a per-frame or per-move path), then calls the same pre-existing
  `undoStroke`/`saveStrokes`/`redraw` the button already called.
- **`harppi.js`'s `hitTest`** is reachable only from `chart-tools.js`'s `findHit`, which is called
  only from `onPointerDownCapture` (confirmed by reading `chart-tools.js`'s own `findHit`/
  `onPointerDownCapture`/`onPointerMoveCapture` — there is no hover/move-triggered hit-testing
  anywhere in this module, before or after this stage). Adding a second tool kind with a
  heavier-than-the-ruler `hitTest` (four candidate zones instead of two, each a distance check
  against a derived point) does not change this from a once-per-press, O(tool-instance-count)
  lookup — unchanged shape from the standing MONITOR already on record for `findHit`/
  `findNearestSnapEdge`.
- **`harppi.js`'s geometry helpers** (`markerPoint`, `hingePoint`, `apexHalfAngleRad`,
  `hingeHeightPx`, `swingAngleDeg`, `freeMarkerDrag`, `freeNeedleDrag`, `hingeDragSpreadPx`) are all
  O(1) — a handful of trig calls and one small allocated object each, called a bounded number of
  times per event (once or twice per `pointermove`/`pointerdown`/`draw()` call), never inside a
  loop over tools, strokes or points.
- **The full-tool-list/full-stroke-list redraw per animation frame** (`chart-tools.js redraw()`,
  `drawing.js redraw()`) is the one standing MONITOR carried forward unchanged in shape from
  `performance-review.md` and `performance-review-snap.md`. This stage adds a second, somewhat
  heavier-per-instance tool kind to the same loop (harppi's `draw()` does more trig and a tick-list
  rebuild than the ruler's), but does not change the loop's own shape or introduce a new O(n²) or
  full-dataset path.

### Verdict
APPROVED — MONITOR

No NOW items. The one new cost shape worth naming (harppi's own per-frame tick-list rebuild,
`quadrantTickList`, up to `HARPPI_MAX_TICKS=4000`) is already built correctly — once per `draw()`,
not duplicated the way the ruler's own tick list once was — so there is no cheap, safe,
no-behavioural-risk fix available the way there was for that earlier defect; it is real only at
the validated upper edge of `tools-config.json`, same proportionality call already made twice for
the structurally identical ruler case. Every other change in this batch (the generalised Shift-
rotate/handle dispatch, the marker-end external-stroke path, `rulerDimensionsPx`,
`config-comments.js`, the Cmd-Z handler) is either O(1) additional work on an already-hot path, a
new route to an already-assessed cost, or confirmed off any hot path by reading the call sites —
none introduces a new full-dataset iteration, a new redundant-allocation class, or main-thread
blocking.
