### Performance Review

Batch: whole RC-3 feature (ruler + chart-tools manager + drawing-layers + touchpad wheel-pan fix)
· `868db5a3`..`452917fe`

No hard real-time budget applies here — this is a browser UI tool (OpenSeadragon viewer), not
Petrobrain Runtime. The bar is "no visible jank on a desktop browser or a tablet while panning,
zooming, dragging a tool, or drawing" — roughly a 16 ms/frame budget during an animating gesture,
not a hard constraint.

### Findings

#### Ruler tick list built twice per draw call
- **Location:** `raster-chart-viewer/static/ruler.js`, `factory(...).draw` (lines 427 and 440) —
  `core.buildTickList(tool.lengthPx, spec.minorTickKm * CHART_PX_PER_KM, spec.majorTickKm *
  CHART_PX_PER_KM)` is called once to draw the tick marks and again, with identical arguments, to
  draw the major-tick labels. Each call allocates a fresh array of `{offsetPx, major}` objects
  (`buildTickList`, ruler.js:110-139).
- **Risk:** `draw()` runs once per ruler instance on every `update-viewport`/`resize` tick
  (chart-tools.js `redraw()`, called on every pan/zoom animation frame and on every
  `onPointerMoveCapture` while dragging) — so this is a genuine per-frame hot path, not a one-off.
  At the shipped default (`DEFAULT_RULER_SPEC`: 10 km / 0.5 km minor → 21 tick objects) the doubled
  cost is trivial (a few dozen small allocations per ruler per frame) and not a credible risk by
  itself. It becomes a real, non-theoretical cost at the *validated* upper end of what
  `tools-config.json` (U27) actually accepts: `RULER_MAX_TICKS = 4000` is a real, enforced bound
  (`rulerSpecFromConfig`, ruler.js:182-184), not a "nobody would configure that" number — e.g. a
  2000 km ruler with a 0.5 km minor tick (4000 ticks, passes validation) doubles to 8000 small
  object allocations and 8000 redundant divide/round/compare operations, *per ruler instance, per
  frame*, for every frame a ruler with that spec is on screen (every ruler shares one spec, so this
  is multiplied by however many ruler instances the user has added, not capped at one).
- **Action:** NOW — the fix is a pure extraction with no behavioural change and no regression risk:
  compute the tick list once per `draw()` call and reuse it for both the stroke loop and the label
  loop.
- **Mitigation:** in `draw()`, replace the two `core.buildTickList(...)` calls with one
  `var ticks = core.buildTickList(tool.lengthPx, spec.minorTickKm * CHART_PX_PER_KM,
  spec.majorTickKm * CHART_PX_PER_KM);` above the tick-drawing loop, then have both
  `ticks.forEach(...)` loops (the tick marks and, inside the `labelHeightPx >= LABEL_MIN_SCREEN_PX`
  branch, the labels) reuse that one array.

#### Full-tool-list / full-stroke-list redraw on every viewport-change frame
- **Location:** `raster-chart-viewer/static/chart-tools.js` `redraw()` (lines 260-275, iterates
  every registered tool instance and calls its `draw`) and `raster-chart-viewer/static/drawing.js`
  `redraw()` (lines 486-509, iterates every visible layer's every stroke and every point in it,
  unchanged in shape from the RC-2 review).
- **Risk:** both are full re-walks of their respective data on every pan/zoom animation frame —
  no committed-geometry caching, no dirty-rect tracking. This is the same shape as the RC-2
  finding (`project_rc2_drawing_redraw_cost_shape` in agent memory): credible at a stress scale
  (many strokes/points, or — new in this batch — many ruler instances each paying the tick-list
  and `screenPxPerChartPx()` cost above), not at the scale the plan itself expects ("a handful of
  rulers at most" — plan.md's own Risks section already calls this out and explicitly declines to
  treat it as a performance-review trigger by itself). Each ruler's `draw()` also independently
  recomputes `screenPxPerChartPx()` via two fresh viewport projections (ruler.js:360-366) even
  though that scale is identical for every tool instance in the same frame (OpenSeadragon's
  pan/zoom transform is uniform across the viewport) — a small amount of avoidable duplicated work
  across instances, not a new risk class.
- **Action:** MONITOR — proportionate to the plan's own stated scale assumption; no live tablet
  acceptance has happened yet for RC-3 (mirrors the RC-2 review's own posture). Revisit if the
  user adds many tool instances during live testing, or if `#needs-flight` acceptance shows jank.
- **Mitigation if it is ever needed:** bake committed geometry (strokes, tool instances not
  currently being dragged) into an offscreen bitmap on the low-frequency events that actually
  change them (stroke commit/undo/clear, tool add/remove/drag-end), and blit that bitmap plus only
  the actively-changing item on the hot path — same shape already on record for drawing.js.

### Also checked, no credible risk found

- **The RC-2 double-redraw bug (`update-viewport` + `animation` both firing per animating frame,
  doubling `drawing.js`'s redraw cost) is fixed in this batch**, confirmed by reading the vendored
  OpenSeadragon source reasoning carried over into the code comment: `drawing.js`:720-726 now
  registers `redraw` on `update-viewport`/`resize` only, with the `animation` handler removed
  (tracked as `RC-B4` point 1, per `plans/rc3-chart-measuring/implementation.md:144-148`).
  `chart-tools.js` was written correctly from the start (only `update-viewport`/`resize`,
  chart-tools.js:428-429) — the new tools-overlay canvas does not reintroduce the bug.
- **`wheel-pan.js`'s per-wheel-event handler**, assessed at touchpad rates (60-120 Hz): one small
  plain-object literal and one `OpenSeadragon.Point` per event, a handful of numeric comparisons
  in `classifyWheelSample`/`looksLikeTouchpadSample`, one `panBy` call. No per-event array/loop
  work, no sessionStorage access. Not a credible risk at this scale.
- **sessionStorage writes** (both `drawing.js`'s stroke store and `chart-tools.js`'s tool-instance
  store): `save()` is called only on gesture-end (`onPointerUpCapture`), `addInstance`,
  `removeInstance` and `clearAll` — never on `pointermove`/drag. Matches the established RC-2
  low-frequency pattern; no new risk.
- **Layer-list scans** (`activeLayer`, `nextLayerId`, `selectLayer`, `setLayerVisible` in
  `drawing.js`): all linear scans over `store.layers`, but only ever called on press/undo/clear/UI
  click — never inside `appendPoint`, which is the actual per-`pointermove` hot path while a
  stroke is being drawn, and operates on the already-held stroke reference directly. No O(layers)
  cost on the drawing hot path.
- **Canvas resize** (`resizeCanvas` in both `drawing.js` and `chart-tools.js`): each now calls its
  own `getBoundingClientRect()` on every redraw tick (previously one such call, now two — one per
  overlay canvas). Both read the same, already-settled layout box with no DOM writes between them,
  so neither forces a fresh layout; `canvas.width`/`height` are only written when they actually
  change. Theoretical doubling, not a credible risk.

### Verdict
APPROVED — MONITOR

One NOW item (the ruler's duplicate `buildTickList()` call) is cheap, safe and worth taking before
merge, but is not a blocking defect — it does not cause a budget violation at the feature's
documented expected scale, only at the validated upper edge of `tools-config.json`. Everything
else is either already fixed in this batch (RC-B4) or carried forward as MONITOR, consistent with
the plan's own stated risk posture and the prior RC-2 performance review.
