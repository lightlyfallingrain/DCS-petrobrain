### Performance Review

Batch: `feature/rc3-harppi-look` (H17-H24, U33: compass-body redraw, part-based hit test,
grab-relative rotate/scale drags via a bounded numeric solve, metal scale band, pen-colour
key shortcuts) · `main` (`32369444`)..`a0af8ed2`

No hard real-time budget applies here — this is a browser UI tool (OpenSeadragon viewer), not
Petrobrain Runtime. The bar carried over unchanged from the three prior RC-3 passes
(`performance-review.md`, `performance-review-snap.md`, `performance-review-harppi.md`): no
visible jank on a desktop browser or tablet while panning, zooming, dragging a tool, or drawing.
Scale: single user, LAN, a handful of tool instances (plan.md's own stated assumption, unchanged).

### Findings

#### `drawCompassBody` draws ~9 filled polygons and creates 3 gradients per harppi instance per frame
- **Location:** `raster-chart-viewer/static/harppi.js` `drawCompassBody` (~line 858, called once
  per instance from `draw()`) plus the new metal scale band (`draw()`, ~line 1116,
  `createRadialGradient`).
- **Cost shape:** replaces the old draw (2 line segments + 3 filled circles, no gradients) with:
  2 `fillMetalBar` calls (each one `ctx.createLinearGradient` + one `fillPolygon`), 7 more
  `fillPolygon`/`taperedQuad` calls (grip, needle tip, pen body/cone/lead, clamp, hinge block),
  and one `ctx.createRadialGradient` for the band behind the bow scale. Each `fillPolygon` is a
  `beginPath`/`moveTo`/3×`lineTo`/`closePath`/`fill`/optional `stroke`. `taperedQuad` and
  `pointAlong` each allocate one or two small objects per call. All of this runs once per harppi
  instance on every `update-viewport`/`resize` redraw tick (`chart-tools.js redraw()`) — the same
  per-frame hot path the three prior RC-3 reviews already established.
- **Risk assessed, not credible at this scale:** every count above is fixed per instance
  (independent of spread, zoom, or tick count) — there is no new loop over a dataset, only more
  canvas calls than the shape it replaces. Gradient *creation* is cheap (color-stop bookkeeping);
  the fill cost scales with the pixel area actually painted, which here is a handful of thin bars
  and a narrow annular band, not a large surface. At "a handful of instances," this is a small,
  bounded increase in per-frame canvas work, the same proportionality call already made twice for
  the bow tick list (`performance-review-harppi.md`) and the full-tool-list redraw
  (`performance-review.md`).
- **Action:** MONITOR — same posture as the standing full-tool-list redraw MONITOR. Revisit only
  if live use adds many simultaneous harppi instances, or if acceptance shows jank while panning/
  zooming with several on screen.
- **Mitigation if it is ever needed:** the compass body only changes shape when `armPx` or the
  marker colour changes (not every frame) — it could be pre-rendered to an offscreen canvas/bitmap
  on those low-frequency events and blitted on the per-frame path, the same caching shape already
  on record for `drawing.js`'s committed strokes.

#### `hitTestHarppiParts` — up to 6 segment/band checks per instance, per press
- **Location:** `raster-chart-viewer/static/harppi.js` `hitTestHarppiParts` (~line 173), called
  only from `tool.hitTest`, which is reachable only from `chart-tools.js`'s `findHit` →
  `onPointerDownCapture` (confirmed by grep: `hitTest`/`findHit` do not appear in
  `onPointerMoveCapture`, unchanged from the prior review's finding for the old `hitTestHarppi`).
- **Cost shape:** up to 5 `distanceToSegment` calls (pen segment, grip segment, degenerate hinge
  "segment", needle segment, pen-arm segment) plus one `onBowBand` check (one `atan2`, one `sqrt`,
  one more `atan2`+`sin`+`cos` for the wrap) — heavier than the old 4-circle test, but still O(1)
  per instance, on a discrete `pointerdown` event, not a per-frame or per-move path.
- **Risk assessed, not credible:** a one-time O(handful-of-instances) lookup on a user press, same
  proportionality already accepted for `findHit`/`findNearestSnapEdge` in the two prior reviews.
- **Action:** APPROVED, no monitoring needed beyond the standing `findHit` MONITOR already on
  record.

#### `solveArmSpotDrag` — up to 114 numeric-solve iterations per `pointermove` during a Shift-drag
- **Location:** `raster-chart-viewer/static/harppi.js` `solveArmSpotDrag` (~line 348), called from
  `handleDrag`'s Shift branch and from `shiftDrag`, i.e. once per `pointermove` while Shift-dragging
  the pen arm or the needle arm.
- **Cost shape:** a fixed 64-sample coarse scan over `[lo, hi]` followed by up to 50 bisection
  refinement steps — both counts are constants (`N = 64`, the `for (k = 0; k < 50; k++)` loop),
  independent of `armPx`, spread range, or zoom. Each iteration calls `err()` → `rel()` →
  `armSpotLocal()`, which allocates one or two small `{x, y}` objects and does one `sqrt` plus a
  handful of multiplies. Worst case ~114 calls × ~2 objects ≈ 228 short-lived object allocations
  and ~114-228 `sqrt` calls per `pointermove`.
- **Risk assessed, not credible at this scale:** this is bounded and data-independent — it does
  not scale with tool-instance count, spread, or anything that grows with use (only one gesture is
  ever active at a time). At realistic pointer rates (60-120 Hz during an active drag) this is a
  few hundred flops and well under a microsecond-to-low-microsecond budget per move, the same
  order of per-move allocation already accepted for OpenSeadragon's own unconditional `Point`/
  array churn on every `pointermove` (`performance-review-snap.md`'s finding, same reasoning
  applies here) — a numerical solve substituting for what might otherwise be a closed form, not a
  new cost *class*.
- **Action:** MONITOR, not NOW — there is no realistic scale at which this project operates (single
  user, a handful of instances, one active drag at a time) where 114 bounded iterations of O(1)
  arithmetic becomes a frame-budget problem. Worth naming because it is the heaviest per-move
  computation this batch adds, but not worth a closed-form rewrite without evidence (e.g. live
  jank during a Shift-drag) that it is actually costing anything.
- **Mitigation if it is ever needed:** cut `N` down (32 generally brackets the same monotonic
  function fine) or replace the scan+bisection with a closed-form solve for `armSpotLocal`'s
  inverse, which is algebraically tractable (a fixed-arm-length circle intersection) — not
  attempted here since there is no measured cost to justify the rewrite risk.

### Also checked, no credible risk found

- **The reading-index mark** (`draw()`, H18) is one more line segment per instance per frame —
  O(1), same order as the bow-arc stroke already reviewed.
- **No new full-dataset iteration or per-frame redundant query.** The bow tick list
  (`quadrantTickList`, MONITOR since `performance-review-harppi.md`) is unchanged in shape by this
  batch; this batch does not touch it.
- **U33's pen-colour key shortcuts** (`drawing.js` `colorKeysFromConfig`, `onKeyDown`'s new
  single-character branch): a small object built once per `setConfig` call (page load / config
  reload only), and the `onKeyDown` branch is a user-paced `keydown` event, not a hot path. `grep`-
  confirmed `colorKeysFromConfig` is called only from `setConfig`, never from a per-frame or
  per-move path.
- **`onModeChange` → `chartTools.redraw()`** (index.html, H22) fires once per colour/hand-mode
  selection — a discrete UI click, not a per-frame or per-move event. One extra `redraw()` call on
  an already low-frequency action; not a new cost class.
- **`terrainSelect.blur()`** (index.html, U33) is a one-line DOM call on a `change` event (once per
  terrain switch) — not a hot path.
- **`grabRef`-based drag model** (harppi.js `takeGrab`/`swingFromGrab`/`rotateScaleAbout`): O(1)
  per `pointermove`, same order as the pre-existing per-move handle-drag path reviewed in
  `performance-review-harppi.md`'s "generalised Shift-rotate/move dispatch" finding. `rotateScaleAbout`
  is a handful of trig ops and one small object, called at the same once-per-move rate the old
  `swingAngleDeg` already ran at.

### Verdict
APPROVED — MONITOR

No NOW items. The batch adds real per-frame cost (more canvas draw calls and gradients in
`drawCompassBody`) and real per-move cost (`solveArmSpotDrag`'s bounded numeric solve), but both
are O(1) per instance/per move, independent of any growing dataset, and proportionate to the
project's own stated scale (single user, a handful of instances, one active drag at a time) — the
same proportionality call already made three times for this tool kind. Nothing here introduces a
new full-dataset iteration, a new redundant-allocation class beyond what browser pointer events
already produce unconditionally, or main-thread-blocking work outside the per-frame/per-move
budget this UI already operates under.
