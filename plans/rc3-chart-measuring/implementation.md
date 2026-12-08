### Implementation Summary

RC-3 stage 1 (the measuring ruler) built as planned, then reshaped mid-task for U17 ("all tools
on the glass together" — ruler, harppi, compass rose at once; see "Mid-task design input" below),
without building the other two tools. Final shape: one new `static/glass-tools.js` (the handling
shared by every glass tool), one new `static/ruler.js` (the ruler's own shape, built on
`glass-tools.js`), `static/index.html` wired to both alongside the existing `drawingController`,
two new test files. No change to the Python server or tile code. `drawing.js` got one line
removed (RC-B4's double-redraw fix, taken since the shared redraw was touched anyway, per the
plan).

### Implementation choice: a real DOM element per tool, sibling of `#viewer`, not routed through OpenSeadragon events

The plan asked for a choice between a real DOM element (absolutely positioned, CSS-rotated,
`touch-action: none`) and routing the ruler through OpenSeadragon's own canvas events as
`drawing.js` does, and to justify it.

**Chosen: a real DOM `<canvas>` per tool, sibling of `#viewer` under a new shared wrapper
`#chart-area`, not a descendant of it.** This follows directly from U13 ("the ruler lies on the
glass" — its position/angle/length are screen coordinates, never chart coordinates): since a
glass tool is never expressed in chart space, there is nothing OpenSeadragon's viewport math
would ever need to do for it, and keeping it on its own DOM subtree turns "stop OpenSeadragon
reacting" from a per-gesture suppression problem (what `drawing.js` has to do, because it draws
through the *same* canvas OpenSeadragon pans/zooms) into a structural non-problem for a tool's own
first pointer. Verified against the vendored `openseadragon.min.js` (4.1.1), not assumed:

- OpenSeadragon's `MouseTracker` binds its real `pointerdown`/`wheel`/`click`/etc. listeners via a
  generic `getElement(e).addEventListener(...)` to the *specific* element each tracker was
  constructed with (`this.canvas`/`this.container`, both descendants of `#viewer`). A native event
  whose `target` is a sibling subtree's element (a tool canvas, under `#chart-area` but not under
  `#viewer`) is never dispatched to a listener bound to an unrelated element — no
  `stopPropagation` needed, because there is no shared ancestor path between the two subtrees below
  `#chart-area`.
- Checked specifically for a `document`/`window`-level bypass of this isolation (the one way the
  "different subtree" argument could be wrong): found exactly one real case,
  `c.addEvent(window.top, i.upName, i.upHandler, !0)`, a legacy fallback for browsers without native
  `setPointerCapture`, used to keep tracking a release outside the pressed element's bounds. Traced
  its call site: it is armed only from inside the handler that processes a `pointerdown` that
  already reached OpenSeadragon's own tracked element in the first place — never armed for a
  pointer OpenSeadragon never saw press. Modern browsers use `element.setPointerCapture()` directly
  instead, with no global listener at all. Either path is unreachable for a pointerdown that never
  reaches OpenSeadragon's canvas/container.
- `wheel`, `click` and `dblclick` are in the same `subscribeEvents` list, bound the same way — a
  wheel event or click targeting a tool never reaches OpenSeadragon's subscribed handler either,
  so no `gestureSettings*` sweep (the mechanism `drawing.js` needs for `clickToZoom`/`flickEnabled`/
  `dblClickToZoom`) is needed for any glass tool's own interactions at all.
- Full findings recorded as agent memory:
  `.claude/agent-memory/implementer/reference_openseadragon_sibling_dom_overlay_isolation.md`.

**The one case this does not cover structurally: a twist's second finger, which the plan requires
to be allowed to land "anywhere" — including inside `#viewer` itself**, where it *would* reach
OpenSeadragon's own tracked element (as an apparent new single-contact press) unless stopped. This
needs the same technique RC-2's multitouch-cancel fix already established — native capture-phase
pointer listeners on a common ancestor, running structurally before OpenSeadragon's own listener by
DOM capture-phase ordering — just bound one level higher: on `#chart-area` (the new wrapper, common
ancestor of every tool's element and of `#viewer`'s own descendants), not on `viewerElement`/
`#viewer` itself (which is not an ancestor of a sibling overlay). `glass-tools.js`'s
`onPointerDownCapture`/`onPointerMoveCapture`/`onPointerUpCapture` are that mechanism — see "Mid-task
design input" below for why this now lives in a shared manager rather than in `ruler.js` itself.

**Why not route through OpenSeadragon events, the alternative:** it would have meant reusing
`canvas-press`/`-drag`/`-release` plus a `gestureSettings*` sweep exactly like `drawing.js`'s, for a
widget that never needs chart coordinates and is never panned/zoomed with the chart (its whole
point, per U13). That would also complicate hit-testing: OpenSeadragon's events give a chart-image
point, not a rotated-rectangle screen hit test, so the ruler would have had to do its own hit-test
math for "is this press on the ruler, and is it on the body or an edge." The DOM-element approach
gets rotation-aware hit-testing for free from the browser (a CSS `rotate()` transform rotates the
element's hit-test region along with its paint, confirmed by the resulting behaviour matching the
visual rectangle in manual testing) and needed no coordinate transform code for a tool's position
at all — only the engraving (tick list) needs the chart's zoom.

### Mid-task design input: U17, "all tools on the glass together" — the code reshaped, not the ruler's behaviour

Partway through this stage, `plans/rc3-chart-measuring/plan.md` gained U17 (the user, 2026-12-08):
*"All of these tools can be 'on the glass' at the same time"* — one ruler, one harppi, one compass
rose, all out at once (one of each, U6); *"the tool last touched comes to the top and gets the
press"*; hit-testing, the press-priority contract and gesture handling should all work against a
**list** of tools, not an assumption that the ruler is the only one. `compass-rose-spec.md`
("similarly... the ruler's acceleration and wheel-only momentum") and `harppi-spec.md` (its own,
different controls) describe the other two tools, read for context (per the task, not merged into
this branch) but **not built here**.

**What changed: the handling that was inside `ruler.js`'s `createController` moved out into a new
`static/glass-tools.js`, a manager shared by every glass tool.** The ruler's own *behaviour* is
unchanged — every acceptance item in the plan's "Stages" section still holds, and the test
coverage for it is unchanged in substance, just relocated to match where the code now lives:

- **One set of capture-phase pointer listeners on `#chart-area`**, not per-tool, decides which
  tool (if any) a press belongs to and arbitrates a second-finger twist. It replaces `ruler.js`'s
  own `onPointerDownCapture`/etc. with the same logic, generalised: `findTool(e.target)` looks up
  whichever registered tool's element the browser's own hit-testing already resolved as the
  target — the browser, not this code, decides z-order/overlap, because `e.target` is already
  whichever tool is topmost at that point. "Hit-testing... works against a list of tools" (U17) is
  satisfied by this lookup, not by any new geometry.
- **"The tool last touched comes to the top"** is `bringToFront(tool)`: re-appending an
  already-attached DOM node moves it to the end of its parent's children, which is also the top of
  the paint order among `z-index: auto` siblings — so the next overlapping hit test naturally
  favours it, with no manual z-index bookkeeping. Called on grab (pointerdown) and on the first
  wheel event over a tool, both read as "touching" it.
- **The one active gesture now carries which tool it belongs to** (`gesture.tool`), rather than
  being implicit state inside a single tool's closure — `gesture.tool.center`/`angleDeg` are
  mutated directly and `gesture.tool.applyTransform()` is called, exactly the same operations
  `ruler.js` did on its own `tool` object before, just addressed through a reference instead of a
  closure.
- **Momentum and wheel-acceleration bookkeeping moved from `ruler.js`'s `state` onto generic fields
  the manager adds to each registered tool** (`wheelAccel`, `momentumVelocityDegPerSec`,
  `momentumRafId`, `momentumLastMs`, and a `cancelMomentum()` method) — unchanged mechanics, now
  parameterised by `tool` instead of hardcoded to the one ruler, so a second tool gets its own
  independent momentum for free.
- **`clampCenter`'s signature changed from `(center, lengthPx, widthPx, angleDeg, viewportW,
  viewportH)` to `(center, halfWidthPx, halfHeightPx, viewportW, viewportH)`** — deliberately
  shape-agnostic. The old signature baked in a rotated-*rectangle* AABB formula, which is wrong
  for a disc (a circle's bounding box is a constant `2 × radius` on both axes regardless of
  rotation; a square-shaped rectangle's AABB is *not* constant with angle — it grows at 45°). The
  rectangle formula moved to `ruler.js` itself as `rectHalfExtent(lengthPx, widthPx, angleDeg)`,
  the ruler's own contribution to the shared, generic clamp — a future disc tool supplies its own
  trivial `{halfW: radius, halfH: radius}` instead.
- **This is the literal form of "a second tool is an instance with a different draw/hit shape, not
  a copy" (orchestrator's instruction, from `compass-rose-spec.md`'s own wording):** the tool
  interface a future `compass-rose.js` would need to satisfy is exactly what `ruler.js` already
  satisfies — `element`, `isGrabbable()`, `isOut()`, mutable `center`/`angleDeg`, `applyTransform()`,
  `redrawFace()`, `boundingHalfExtent()` — registered with the same `manager.registerTool(tool)`
  call. Nothing about the manager assumes "rectangle" or "ruler" anywhere; it was checked by
  re-reading `glass-tools.js` end to end for any such assumption before considering this done.
- **Deliberately not generalised, because nothing asked for it yet:** no `discHalfExtent` helper,
  no compass-rose/harppi code, no persistence of z-order (U6/U17 "order is not stored" already
  matches not storing anything — array order is rebuilt fresh on page load since `tools` starts
  empty).

### Shape of the code — not forking RC-2's plumbing

- **Not forked, reused as the same convention:** the `onTierOpened(terrainKey, tier)` method shape
  (RC-2's own 32m-tier gating), the choice to register on the same OpenSeadragon viewport events
  (`update-viewport`, `resize`, now dispatched once by the manager to every registered tool), and
  the native-capture-phase-pointer-listener *pattern* RC-2's multitouch fix established (now
  applied one ancestor level higher, at `#chart-area`, and shared across every tool rather than
  bound per-tool). `index.html` calls `rulerController.onTierOpened(...)` right alongside
  `drawingController.onTierOpened(...)`, in the same `.then()` callback.
- **Not shared as the same code, deliberately, with the reason stated:** the glass-tools manager's
  gesture bookkeeping is a separate mechanism from `drawing.js`'s `touchIds`/`multiTouch`, because
  the two needs are genuinely different — RC-2 *cancels* a stroke the instant a second finger
  lands; a glass tool *incorporates* a second finger as a twist input. Folding them into one state
  machine would have coupled two behaviours that diverge at the one moment that matters.
- **RC-B4 point 1 (double redraw per frame) fixed here**, since the shared redraw was touched
  anyway while wiring the glass-tools manager's own `update-viewport` handler: `drawing.js`'s
  `viewer.addHandler("animation", redraw)` registration was dropped, leaving only
  `update-viewport` (which OpenSeadragon already raises on every tick `animation` would have, per
  the performance review's own finding). `raster-chart-viewer/ROADMAP/RC-B4.md` updated. Point 2
  (no cache of finished strokes) is untouched — out of this stage's scope, and each glass tool's
  own small canvas is already the small-dedicated-surface mitigation the backlog entry describes,
  just applied to a new kind of widget rather than to RC-2's existing one.
- **The press-priority contract is explicit and does not depend on registration order**, per the
  plan's requirement: `glass-tools.js`'s `onPointerDownCapture` is the single decision point for
  every tool (ahead of anything OpenSeadragon or `drawing.js` sees for a tool-owned pointer), and
  it is the *only* place that decides; nothing else second-guesses it.

### Engraving: ticks, steps, and a deliberate gap between two "drop" thresholds

`buildTickList(pxPerKm, lengthPx)` picks a minor step from the 1-2-5 × 10^n ladder so its screen
spacing clears `MIN_MINOR_TICK_TARGET_PX` (10px, tuned by eye), then draws medium (5×) and major
(10×) ticks at exact multiples of that step, labelling major ticks and skipping every Nth when
`MIN_LABEL_SPACING_PX` (150px) would otherwise collide. A major label always exists at 0; the
outermost *labelled* major tick carries the "km" unit once (e.g. "0, 100, 200 ... 1000 km"),
matching the plan's "0, 10, 20 … 100 and 'km' at the end" generalised to a scale-dependent step.

**Worth flagging:** the plan also asks to "drop any tick class whose spacing is under ~4 px"
(`MIN_TICK_SPACING_PX`). Given `MIN_MINOR_TICK_TARGET_PX` (10) is already ≥ `MIN_TICK_SPACING_PX`
(4), and medium/major are always 5×/10× the minor step, **the per-class drop check can never
actually trigger at today's constants** — the minor-step selection already guarantees every class
clears the floor before the drop check ever runs. This is correct behaviour (ticks are never shown
unreadably dense), but it means the drop logic is a defensive floor decoupling the two constants
for future retuning, not the day-to-day mechanism. `tests/js/ruler.test.mjs` tests this as an
invariant (a sweep across pxPerKm values, asserting every drawn class clears the floor) rather than
claiming to exercise an unreachable branch, and the code comment next to `MIN_TICK_SPACING_PX`
says so. `MIN_LABEL_SPACING_PX` (150) is deliberately set above the guaranteed major spacing floor
(100) specifically so the label-collision skip *is* reachable and is tested with a concrete case.

### Other behaviour notes

- **Moving vs. twisting is a single small state machine inside the manager** (`gesture`, mode
  `"move"` or `"twist"`). **Deliberate simplification, not a plan requirement dropped:** either
  finger lifting ends the whole gesture, rather than downgrading a twist back to a plain drag on
  the remaining finger. The plan only specifies behaviour while both fingers are down; re-grabbing
  after lifting one finger is cheap to add later if the user wants it on first flight.
- **Momentum decay uses `requestAnimationFrame`**, reading `tool.momentumVelocityDegPerSec` fresh
  each tick so a new wheel event arriving mid-decay can hand the loop a new velocity without
  restarting it (avoids a one-frame "dt from scratch" dip). A fresh start's first tick stamps its
  own baseline (`dtMs === 0` that frame), which `decayMomentumStep` treats as a pass-through rather
  than a stop — an early version of this (treating `dtMs <= 0` uniformly as invalid) killed
  momentum on its own first frame; caught before committing by tracing the state machine by hand,
  not by the test suite, since the pure function's unit tests pass either way (noted here because a
  future touch to this function should keep the `dtMs === 0` case distinct from a genuinely invalid
  one).
- **Wheel rotation and the twist share no state** — a wheel spin never starts a twist and a twist
  never touches `wheelAccel`/momentum, matching U16 ("momentum is for the mouse wheel only").
- Ruler width is a plain `RULER_WIDTH_PX = 56` screen px, per the plan's own figure; length is
  `RULER_VIEW_FRACTION * chartAreaElement width` at the moment it is toggled out, and is not
  recomputed on resize (only re-*clamped* in position, per U15's literal wording — "re-clamped so
  the ruler stays on screen on a resize" says nothing about re-deriving the length).
- Each glass tool's own canvas is its own small surface (the ruler's: lengthPx × 56px, not the
  full viewport), so moving or rotating it only ever updates a CSS `transform` (cheap); the tick
  engraving is repainted only on an actual viewport zoom change or when the tool is (re)shown,
  never on a move/rotate frame.

### Files Changed
- `raster-chart-viewer/static/glass-tools.js` (new) — pure core (angle normalisation,
  wraparound-safe angle delta, twist angle, wheel-rotation-with-acceleration, momentum-decay step,
  shape-agnostic viewport clamping) plus the DOM/pointer/wheel manager (`createManager`): the
  tool registry, the capture-phase gesture arbitration across every registered tool (U17), and the
  per-tool wheel/momentum loop.
- `raster-chart-viewer/static/ruler.js` (new) — the ruler's own pure core (1-2-5 tick-step/list,
  rotated-rectangle bounding shape) plus a thin DOM wiring layer (`createController`) that builds
  the ruler's element/engraving/toolbar button and registers it with a `glass-tools` manager; same
  dual-export shape as `drawing.js`.
- `raster-chart-viewer/static/drawing.js` — dropped the redundant `viewer.addHandler("animation",
  redraw)` registration (RC-B4 point 1).
- `raster-chart-viewer/static/index.html` — added `#chart-area` (new shared wrapper for `#viewer`
  and `#draw-overlay`, repointing their CSS from `top: 44px` to `top: 0` relative to it) and
  `#ruler-toolbar`; constructed the one `glassTools` manager and the `rulerController` on top of
  it, and called `rulerController.onTierOpened` alongside `drawingController`'s.
- `raster-chart-viewer/CLAUDE.md` — Structure and Testing sections updated for `glass-tools.js`,
  `ruler.js` and their test files.
- `raster-chart-viewer/ROADMAP/RC-B4.md` — point 1 marked fixed, with the branch that fixed it.
- `.claude/agent-memory/implementer/reference_openseadragon_sibling_dom_overlay_isolation.md`
  (new) — the sibling-subtree isolation finding, for the next glass tool (compass rose, harppi)
  built the same way.

### Tests Added
- `raster-chart-viewer/tests/js/glass-tools.test.mjs`, 20 cases against the shared pure core (no
  DOM): angle normalisation (wrap, negative, non-finite → 0); shortest angular delta across the
  0/360 seam; twist angle from two points (cardinal directions, coincident-points → null,
  non-finite → null); wheel rotation (first event, a zero-interval back-to-back event with max
  acceleration and no divide-by-zero, outside-the-window with a clean velocity, negative
  direction, zero-deltaY no-op, non-finite input, and the sane-values velocity clamp in both
  directions); momentum decay (normal step, snap-to-stop, the `dtMs === 0` pass-through, and
  non-finite/negative-dt rejection); shape-agnostic viewport clamping, now exercised with plain
  half-extents (in-bounds, out-of-bounds, longer-than-viewport centring, non-finite fallback).
- `raster-chart-viewer/tests/js/ruler.test.mjs`, 11 cases against the ruler's own pure core:
  minor-step selection from the 1-2-5 ladder (including the non-finite/non-positive fallback);
  tick list construction (general case with zero/medium/major/unit-suffix, the label-collision
  skip case, degenerate-input empty result, and a spacing-floor invariant sweep); the rotated-
  rectangle bounding shape (`rectHalfExtent`) at 0°/90° and its non-finite fallback.

### Checks
`raster-chart-viewer/` (only subproject touched):
- `ruff format --check src tests`: pass (19 files already formatted; no Python changed)
- `ruff check src tests`: pass
- `mypy src`: pass (`Success: no issues found in 9 source files`)
- `pytest tests -q`: pass, 55 passed (unchanged — no Python touched by this feature)
- `node --check static/glass-tools.js`, `static/ruler.js`, `static/drawing.js`, and the extracted
  inline script of `index.html`: pass
- `node --test tests/js/*.test.mjs`: pass, 59/59 (25 pre-existing `drawing.test.mjs` + 20 new
  `glass-tools.test.mjs` + 14 `ruler.test.mjs`)

### Notable Discoveries
- Covered above: the `window.top` pointerup fallback is armed only from inside OpenSeadragon's own
  `pointerdown` handler, never for a pointer it never saw press — the key fact that makes the
  sibling-DOM-element approach safe through release, not just through press. Recorded as agent
  memory (see Files Changed).
- `MIN_TICK_SPACING_PX`'s drop-under-4px branch is structurally unreachable at today's other
  constants (see "Engraving" above) — flagging per the project's "state what would falsify a claim"
  norm, since it would be easy for a future reader to assume the branch is load-bearing day-to-day
  when it is currently a defensive floor only.
- No deviation from the plan's behavioural requirements (U1, U6, U8-U17, "Handling, as it now
  stands"). The deliberate simplifications — either-finger-lifting ends a twist gesture, and
  length not re-derived on resize (only re-clamped) — are both scoped to behaviour the plan leaves
  unspecified, not behaviour it specifies differently.
- `compass-rose-spec.md` and `harppi-spec.md` (read from `fcfc1fd8875b0b5078985ab77ac91c3bdda6d8b1`,
  not merged into this branch) were not built, per the orchestrator's explicit instruction, but
  shaped the `glass-tools.js`/`ruler.js` split described above. One open question for whoever
  plans the compass rose next: its hit area is a disc, which needs the tool's own DOM element
  clipped to a circle (e.g. `border-radius: 50%` or `clip-path`) for the browser's native
  hit-testing to match its visual shape the same way a CSS rotation already does for the ruler's
  rectangle — `glass-tools.js`'s manager does not need to know this, since hit-testing is entirely
  delegated to each tool's own element, but the next implementer should verify the clip actually
  constrains pointer hit-testing (not just paint) on the target browsers before assuming it for
  free the way the rotation case was confirmed here.

### Second pass: U18/U19 -- wheel/twist rotation removed, end-handle rotation added

After the first live check (`docs/acceptance/2026-12-08-rc3-ruler-feedback.md`), the user dropped
wheel and two-finger-twist rotation for every tool and asked for a yellow circle at each end of
the ruler instead: dragging one rotates the ruler about the *other* end, which stays fixed.

**Removed from `glass-tools.js` entirely**, not disabled: `WHEEL_DEGREES_PER_EVENT`,
`WHEEL_ACCEL_WINDOW_MS`, `WHEEL_ACCEL_MAX_MULTIPLIER`, `WHEEL_VELOCITY_MAX_DEG_PER_SEC`,
`MOMENTUM_DECAY_PER_SEC`, `MOMENTUM_STOP_DEG_PER_SEC`, `nextWheelRotation`, `decayMomentumStep`,
`twistAngleDeg`, `shortestAngleDeltaDeg` (the last had no remaining caller once `applyTwist` was
removed), the per-tool wheel listener and momentum `requestAnimationFrame` loop, and the momentum
fields `registerTool` used to add to each tool. Their tests are gone from
`glass-tools.test.mjs` the same way, not left skipped.

**Hit-testing changed from DOM-native (`event.target`) to pure script, for every zone, not just
the new handles.** The first pass's own `findTool(element)` relied on the browser resolving a
native pointer/wheel event onto whichever tool's DOM element visually sits there, which worked for
the ruler's rotated-*rectangle* body (confirmed by testing) but left an open question, flagged in
this file's own "Notable Discoveries" above, for a future *circular* hit area: whether a CSS
clip (`border-radius`/`clip-path`) actually constrains hit-testing, not just paint, on the target
browsers. Rather than resolve that open question for the handles only, `glass-tools.js`'s manager
now does all tool hit-testing itself, in pure script, from the raw pointer position
(`findHit(point)`, trying each registered tool's own `hitTest(point)` top-most first) --
`ruler.js`'s `hitTestRuler` checks the two end-handle circles first (so a handle overlapping the
body rectangle's corner wins), then the body rectangle. This removes the open question rather than
extending it to a second shape, and it is also what makes U18's "the wheel over a tool zooms the
chart... do not swallow it" hold structurally: every tool's own DOM element is now
`pointer-events: none`, so a wheel (or any other) event's native target always resolves straight
through to whatever is beneath -- `#viewer`'s own canvas -- never the tool, with no suppression
code needed for it at all. (Before this pass, a wheel listener was bound directly to the tool's
own element and consumed the event there; now there is no wheel handling anywhere in
`glass-tools.js`.)

**The gesture state machine simplified along with this**: `gesture` now has only one shape
(`{tool, mode: "move"|"rotate", pointerId, ...}`), no `p1`/`p2`/twist branch. A second pointer
landing while a gesture is active abandons it outright (`gesture = null`) and is deliberately left
untouched -- not re-grabbed, not preventDefault'd -- so it can still reach OpenSeadragon's own
trackers. **Known limitation, not fixed here, matching the plan's own "or nothing" wording for
this case**: because the first finger's original `pointerdown` was already intercepted (consumed
before OpenSeadragon ever saw it), OpenSeadragon has no record of that pointer, so the *second*
finger lands as what OpenSeadragon treats as a fresh single-pointer press/pan, not a real two-finger
pinch recovery. The plan says this fallback is "preferred", not a requirement to reproduce a seamless
pinch, so this was not pursued further -- flagging it here for whoever next touches this gesture
path.

**Rotation re-clamps on every gesture end now, not only on resize** (`reclampTool`, called from
`onPointerUpCapture` for both move and rotate, in addition to the existing resize handler) -- per
the plan: "After an end-handle rotation the ruler is re-clamped to stay on screen, as after a
move." This is a small behavioural broadening versus the first pass (which only re-clamped on
resize); it was read as intentional given the plan's explicit "as after a move" phrasing, not just
a new requirement for rotation alone.

**`ruler.js`'s new pure geometry** (both exported, both unit-tested in `ruler.test.mjs`):
- `hitTestRuler(point, center, lengthPx, widthPx, angleDeg)` -- rotates `point` into the ruler's
  own local frame (`toLocalFrame`, a new small helper) and tests the two end-handle circles
  (`HANDLE_HIT_RADIUS_PX`, 14px radius -- "~28 px diameter hit area", U19's own figure) before the
  body rectangle, so a handle's hit area extending past the body rectangle (U19's explicit
  requirement) is natural: the handle check does not care whether the point is inside the
  rectangle at all.
- `rotateAboutHandle(draggedEnd, center, lengthPx, angleDeg, pointerPoint)` -- the fixed end's
  *current* screen position (`endPointScreen`, the inverse of `toLocalFrame`) plus the unit
  direction from it to `pointerPoint` give the new centre (`fixedEnd + (lengthPx/2) * direction`)
  directly, regardless of which end is fixed; the new angle is that direction's own angle when the
  *far* end (handle 1) is being dragged, or that angle plus 180° when the *near* end (handle 0) is
  dragged instead, since the ruler's angle convention is the near-to-far direction specifically.
  Worked by hand for both cases and cross-checked against `endPointScreen` before trusting it (see
  the test file's own comments). Returns `null` -- callers keep the previous centre/angle
  unchanged -- when the pointer sits on the fixed end (no defined direction) or any input is
  non-finite (sane values).

**Visual handles share the ruler's existing canvas, not a second DOM element per handle.** The
canvas is drawn `2 * HANDLE_DRAW_RADIUS_PX` (9px radius, drawn smaller than the 14px hit radius
per U19's "drawn a little smaller") wider and taller than the ruler's own body
(`lengthPx x RULER_WIDTH_PX`), symmetrically, so the canvas's own geometric centre still coincides
with `tool.center` (the CSS rotation's origin) with no change to `applyTransform`'s shape --
`canvasWidthPx()`/`canvasHeightPx()` replace the bare `lengthPx`/`RULER_WIDTH_PX` reads
`resizeRulerCanvas` and `applyTransform` used before. This was simpler than a separate DOM element
per handle (which this pass deliberately avoided, given hit-testing no longer uses the DOM at all
-- a second element would have bought nothing). `boundingHalfExtent()` (feeding `clampCenter`) was
widened to match, so the clamp keeps the drawn handles on screen, not just the body.

**`getEdgeLine()` needed no change at all** to stay correct after a handle rotation, as the plan
asked: it already reads only `center`/`lengthPx`/`angleDeg`/`RULER_WIDTH_PX`, exactly the fields
`rotateAboutHandle` updates (and `lengthPx`, which rotation never touches) -- re-verified by
tracing it, not assumed.

**Files changed this pass**: `static/glass-tools.js` (rewritten: wheel/momentum/twist removed,
hit-testing moved to pure script, gesture state machine simplified, re-clamp on gesture end
added), `static/ruler.js` (end-handle geometry and drawing added, canvas sizing/`applyTransform`
adjusted, `pointerEvents: "none"` set, dead `touchAction`/`cursor` styling removed since the
element no longer receives native pointer events), `static/index.html` (one stale comment line
updated), `raster-chart-viewer/CLAUDE.md` (Testing/Structure sections updated for the above),
`tests/js/glass-tools.test.mjs` (wheel/momentum/twist tests removed, `normalizeAngleDeg`/
`clampCenter` tests kept, 8 total -- counted by `grep -c '^test(' tests/js/glass-tools.test.mjs`),
`tests/js/ruler.test.mjs` (12 new tests for `hitTestRuler` and `rotateAboutHandle` added to the
12 already there -- counted the same way; `review.md`'s own "9" for this file's pre-existing count
was already flagged there as a self-reported-count mismatch against the real file, not fixed by
this pass).

**Checks, this pass** (`raster-chart-viewer/` only; no Python touched):
- `node --check` on `static/glass-tools.js`, `static/ruler.js`, `static/drawing.js`: pass.
- `node --test tests/js/*.test.mjs`: pass, 57/57 (25 `drawing.test.mjs` + 8 `glass-tools.test.mjs`
  + 24 `ruler.test.mjs`, each counted by `grep -c '^test(' <file>`).
- `ruff format --check src tests`, `ruff check src tests`, `mypy src`, `pytest tests -q`: all
  pass, unchanged (55 passed) -- run anyway per the subproject's own verification rule, even
  though no Python file changed.

**Not changed, flagged for the record**: the "Optional Refinement" review.md raised for the first
pass (a second finger landing specifically on the *out* ruler while a draw stroke is already
active elsewhere is grabbed by the tool gesture before `drawing.js`'s own second-touch-cancel
listener sees it) still exists in the same shape -- the decision point moved from `findTool`'s DOM
lookup to `findHit`'s geometric one, but the order of operations relative to `drawing.js`'s own
listener is unchanged. Still not a violation of any stated decision (U17/U18 only specify
behaviour once a tool gesture is already in progress), so left as-is, consistent with the prior
review's own scoping of it as optional.
