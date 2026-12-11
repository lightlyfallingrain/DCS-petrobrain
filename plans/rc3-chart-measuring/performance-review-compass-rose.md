### Performance Review

Batch: `feature/rc3-compass-rose` (R2-R5: the compass rose — drag to move, Shift-drag to turn,
1/5/10 deg engraving, numbers every 10 deg, same whole-disc grab with a pen selected) ·
`main` (`9b60f9fa`)..`73cf9e82`

No hard real-time budget applies here — this is a browser UI tool (OpenSeadragon viewer), not
Petrobrain Runtime. The bar carried over unchanged from the four prior RC-3 passes
(`performance-review.md`, `performance-review-snap.md`, `performance-review-harppi.md`,
`performance-review-harppi-look.md`): no visible jank on a desktop browser or tablet while
panning, zooming, dragging a tool, or drawing. Scale: single user, LAN, a handful of tool
instances (plan.md's own stated assumption, unchanged).

### Findings

#### `draw()` strokes up to 360 ticks and draws up to 36 labels per rose instance, per frame
- **Location:** `raster-chart-viewer/static/rose.js`, `factory(...).draw` (lines 233-313),
  called once per rose instance from `chart-tools.js redraw()` on every
  `update-viewport`/`resize` tick (`viewer.addHandler` at chart-tools.js:615-616) — the same
  per-frame hot path the four prior RC-3 reviews already established.
- **Cost shape:** `ROSE_TICKS.forEach` (line 259) walks a fixed 360-entry array every frame,
  and — for each kind still visible at the current on-screen radius (`visibleTickKinds`) — does
  one `beginPath`/`moveTo`/`lineTo`/`stroke` (one canvas call group per tick, not one path for
  all ticks of a kind). The label loop (line 283) runs up to 36 times, each doing a `ctx.font`
  string reassignment, `ctx.save`/`ctx.rotate`/`fillText`/`ctx.restore`. `screenPxPerChartPx()`
  (line 210) also recomputes two fresh viewport projections per rose instance per frame, the same
  duplicated work already noted for `ruler.js` in `performance-review.md`.
- **Risk assessed, not credible at this scale — same proportionality call made three times
  already:** the tick/label counts here are *fixed* at compile time (360 ticks, 36 labels max),
  not configurable upward the way `ruler.js`'s `RULER_MAX_TICKS = 4000` or `harppi.js`'s
  `HARPPI_MAX_TICKS = 4000` are — `tools-config.json`'s `roses[0]` only configures `radius_km`
  and `label_size_km`, neither of which changes the tick or label count (`roseSpecFromConfig`,
  rose.js:70-94). So unlike the ruler's prior NOW finding (doubled, *and* scalable to 8000 per
  instance per frame), this is a bounded, non-scalable per-instance cost that sits comfortably
  inside the shape already accepted for the ruler's tick list, the harppi bow tick list
  (`performance-review-harppi.md`), and the standing full-tool-list redraw MONITOR
  (`performance-review.md`) — one more per-instance, per-frame cost of the same order, not a new
  class or a new scaling risk. At "a handful of instances" this is at most a few hundred short
  canvas calls per frame, well inside a 16 ms budget on any desktop/tablet browser.
- **Action:** MONITOR — same posture as the standing full-tool-list redraw MONITOR. Revisit only
  if live use adds many simultaneous rose instances, or if acceptance shows jank while panning/
  zooming with several on screen.
- **Mitigation if it is ever needed:** batch same-kind ticks into one `beginPath`/multiple
  `moveTo`+`lineTo` pairs/one `stroke()` instead of one `beginPath`/`stroke()` per tick (cuts the
  canvas-call count, not the trig); cache `screenPxPerChartPx()` once per `redraw()` call and pass
  it to every tool's `draw()` instead of each instance recomputing it, the same mitigation already
  on record for the ruler. Neither is needed at the current scale.

### Also checked, no credible risk found

- **`hitTestRose`** (rose.js:129): one squared-distance check against the radius, reachable only
  from `chart-tools.js`'s `findHit` → `onPointerDownCapture` (grep-confirmed: `hitTest` does not
  appear in `onPointerMoveCapture`) — a discrete `pointerdown` event, not a per-frame or per-move
  path. Cheaper than the already-approved multi-segment harppi hit test.
- **`shiftRotateStart`/`shiftRotate`** (rose.js:141-166): one `atan2`/`sqrt` and a couple of small
  object literals per `pointermove` while Shift-dragging — same order as the already-approved
  `rotateScaleAbout` drag path (`performance-review-harppi-look.md`), and only one rose is ever
  being dragged at a time.
- **`roseSpecFromConfig`** (rose.js:70-94) and the `fetch("tools-config.json", ...)` wiring in
  `index.html`: both run once at page load / config reload, not on any hot path.
- **`ROSE_TICKS`** itself (rose.js:109-115) is built once at module load (an IIFE), not inside
  `draw()` — no repeat-build bug of the kind the ruler's prior NOW finding caught.
- **`roseButton` click / `onTierOpened`**: discrete UI events (button click, terrain/tier switch),
  not hot paths.

### Verdict
APPROVED — MONITOR

No NOW items. The batch adds a bounded, non-scalable per-instance, per-frame cost (fixed 360-tick
and 36-label draw) proportionate to the project's own stated scale and to the same cost class
already accepted three times for this tool family (ruler, harppi, full-tool-list redraw) — and
narrower than those, since nothing in `tools-config.json`'s rose entry can grow the tick or label
count the way the ruler's and harppi's configs can grow theirs. Nothing here introduces a new
full-dataset iteration, a new redundant-allocation class, or main-thread-blocking work outside the
per-frame/per-move budget this UI already operates under.
