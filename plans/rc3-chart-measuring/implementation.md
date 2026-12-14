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

### Third pass: U20-U25/C5-C11 -- chart-anchored tools, 200 km fixed ruler, multiple instances,
### persistence, drawing layers, right-click hand tool

After the second live check (`docs/acceptance/2026-12-08-rc3-tools-on-map-feedback.md`), the user
abandoned the "glass over the map" anchoring model entirely (*"no glass. Tools on the map and they
stay fixed on the map"*) and asked for layers, multiple tool instances, a fixed 200 km ruler and
persistence in the same message. The plan's amendment (U20-U25, C5-C11) re-derives every mechanism
from that one change; this pass builds its current "Stages" batch (the one `plans/rc3-chart-
measuring/plan.md` describes as "Stages" at the top of this file's own section marker, i.e. the
whole six-item list under the 2026-12-08 second amendment).

**Treating the plan's test-impact list as a hypothesis (per the Implementer's own process step),
not a checklist**: the plan's "Stages" section names only `ruler.test.mjs` and
`glass-tools.test.mjs`/`chart-tools.test.mjs` as needing rewriting. It does not name
`tests/js/drawing.test.mjs` -- but U24 changes `drawing.js`'s own store shape from a flat
`{strokes}` array to `{layers, activeLayerId}`, which every one of `drawing.test.mjs`'s existing
assertions against `store.strokes` directly contradicts. This is the "missing entry is the
dangerous one" case the process step warns about: the store-shape change is a direct,
unavoidable consequence of U24, not a scope decision made here, so `drawing.test.mjs` was rewritten
alongside the two the plan did name, and the existing 24 tests' *behavioural intent* (colour
allow-list, non-finite rejection, undo/cancel/clear, screen-width maths, serialize/parse
defensiveness) was preserved, re-expressed against the new store shape, plus new tests for the
layer-management functions themselves and the migration path.

**C8 (rename) done literally**: `glass-tools.js` -> `chart-tools.js` via `git mv` (history
preserved), `PetrobrainGlassTools` -> `PetrobrainChartTools`, `glass-tools.test.mjs` ->
`chart-tools.test.mjs` the same way. Every surviving comment was rewritten for the chart-anchored
model -- no sentence describing "the glass" was left standing as if it still applied, per this
project's own "prune the comment you are standing next to" rule, applied here as a wholesale
rewrite rather than a touch-up, since the whole module's premise changed.

**U20/C7 -- rendering moved from a DOM element per tool to one shared canvas.** The first two
passes' `tool.element`/`applyTransform()`/`resizeRulerCanvas()` machinery is gone entirely: every
tool instance now paints onto one shared `#tools-overlay` <canvas> (new DOM sibling of
`#draw-overlay`, after it in document order so tools paint above every drawing layer, U24) via
`chart-tools.js`'s own `redraw()`, which calls each instance's `draw(ctx, project)` -- `project`
being the same `viewer.viewport.imageToViewerElementCoordinates` conversion `drawing.js` already
uses for a stroke point. This follows directly from U20 (a tool's `center`/`angleDeg`/`lengthPx`
are now chart px, exactly like a stroke) -- a DOM element with a CSS transform has nothing left to
offer once the tool must track *zoom*, not just pan, since CSS cannot re-derive "how many screen px
is one chart px right now" on its own.

**Hit-testing moved from screen-space to chart-space, in one place.** `chart-tools.js`'s capture-
phase `pointerdown`/`pointermove` handlers convert the raw pointer position to a chart (image)
point once (`viewer.viewport.viewerElementToImageCoordinates`), before calling any tool's own
`hitTest`/`handleDrag` -- so every tool's own geometry (`ruler.js`'s `hitTestRuler`,
`rotateAboutHandle`) runs in the same chart-px frame as its stored `center`/`lengthPx`, never a
screen-px one. The press-priority contract itself (capture phase on `#chart-area`, one decision
point, independent of registration order) is unchanged in shape from the second pass -- only what
gets compared against what changed.

**C6, the handle-radius screen-px floor, now has two separate recomputations, each in its own
units, read fresh on every call.** `ruler.js`'s `effectiveRadiusChartPx(nominalChartPx,
floorScreenPx)` resolves the *hit* radius in chart px (`max(nominalChartPx, floorScreenPx /
scale)`) for `hitTestRuler`, which operates in chart space; `draw()` resolves the *draw* radius
directly in screen px (`max(nominalChartPx * scale, floorScreenPx)`) since drawing happens in
screen space after projection. Both read `screenPxPerChartPx()` fresh on every call (never cached),
per the plan's own Risk item about a mid-animation press/frame. Verified by hand at two extremes
(zoomed far out: the floor dominates and the handle stays a constant screen size; zoomed in: the
nominal chart-px size dominates and the handle grows with the body) before trusting it, not just by
the unit tests passing.

**U21 -- the adaptive tick engraving is gone, not adapted.** `pickMinorStepKm`, the old
`buildTickList(pxPerKm, lengthPx)`, `STEP_LADDER`, `MIN_TICK_SPACING_PX`,
`MIN_MINOR_TICK_TARGET_PX` and `MIN_LABEL_SPACING_PX` are all deleted, replaced by
`buildTickList(lengthChartPx, tickStepChartPx)` -- a fixed list, one tick every
`RULER_TICK_STEP_CHART_PX` (625 chart px = 20 km), no medium/major distinction and no labels at all
("tick every 20 km, nothing more", read literally per the user's own "no further logic"). The
ruler's own length is now `RULER_LENGTH_CHART_PX = 6,250` (200 km / 32 m per chart px).

**U22 -- instances, not a singleton.** `chart-tools.js`'s registry is a plain array of instances
(`tools`), each tagged with its own `kind`; `registerKind(kind, factory, dropTargetElement)`
registers a tool *kind*'s instance factory once; `addInstance(kind)` places a new instance at the
current view centre (`viewer.viewport.viewportToImageCoordinates(viewer.viewport.getCenter())`);
`removeInstance(instance)` and `clearAll()` remove one or all. "Last touched comes to the top" is
`moveToEnd(tools, tool)` (a small pure, tested helper) called on every grab, since array order
doubles as both paint order (bottom to top) and hit-test search order (top to bottom) -- no
separate z-index bookkeeping needed, generalising the first pass's DOM-append-order trick to a
plain array.

**Removing an instance by dragging it onto its own toolbar button** is `pointInRect` (pure, tested)
checked at `pointerup`, against whichever element was passed as that kind's `dropTargetElement` to
`registerKind` -- `ruler.js` passes its own "Ruler" button. Only a `"move"`-mode gesture (dragging
the body) can trigger a removal this way; dragging an end handle (a `"rotate"`-mode gesture) never
checks the drop target, since "drag a handle onto a button far away" is not the gesture U22
describes and would be an easy way to rotate-then-accidentally-delete an instance.

**U23/C9 -- persistence moved from each tool controller into `chart-tools.js` itself**, since the
storage format (`petrobrain-rc3-tools:<terrainKey>`, a JSON array of `{kind, center, angleDeg,
lengthPx}`) is generic across every kind, not ruler-specific. `parseTools` is defensive the same
way `drawing.js`'s stroke parsing always has been: an unregistered `kind`, a missing/non-finite
`center`/`angleDeg`, or malformed JSON drops that one entry (or the whole value) rather than
throwing; `lengthPx` falls back to the factory's own default (so a future ruler-length change does
not strand an older saved instance). The manager's own `onTerrainOpened(terrainKey)` is the single
terrain-keyed load point, called once by the page regardless of how many tool kinds are registered
-- `ruler.js`'s own `onTierOpened(terrainKey, tier)` keeps the same two-argument convention as
`drawingController`'s for uniformity, but only uses `tier` (for `setKindEnabled`); `terrainKey` is
unused there now, since the manager owns that lifecycle directly.

**Tier-gating (U1) is now per-kind, not per-instance** (`chart-tools.js`'s `kindEnabled` map): an
instance is never deleted by a tier switch, only skipped in `findHit`/`redraw` while its kind is
disabled -- this is what makes the acceptance item "gone on 64m, reappears on switching back to
32m on the same terrain" true without a second persistence path for "hidden" state.

**U24 -- `drawing.js`'s store became `{layers: [{id, name, visible, strokes}], activeLayerId}`.**
`beginStroke`/`undoStroke`/`clearStrokes`/`cancelStroke` all resolve `activeLayer(store)` first and
act on it alone; `redraw()` iterates layers in order, skipping hidden ones entirely (not just
dimming them). `addLayer`/`selectLayer`/`setLayerVisible`/`listLayers` are the new pure-core
surface; the controller exposes guarded pass-throughs (`addLayer`, `selectLayer`,
`setLayerVisible`, `getLayers`, `isEnabled`), each a no-op while the tool group itself is tier-
disabled, matching every other action the controller already exposes that way. Layer ids are
`"L<n>"`, minted by `nextLayerId` (never reused, even though this stage has no delete) -- the same
"ids are never reused" convention this project already uses for its own backlog/milestone IDs,
applied here at a much smaller scale.

**Migration**: `parseStore` accepts either shape -- an old bare stroke array is wrapped into one
`"Layer 1"` layer (the exact shape `createStore()` builds fresh), so a session recorded before this
pass is never silently dropped; the new `{layers, activeLayerId}` object is parsed layer-by-layer
with the same defensive posture `parseStrokeList` (factored out of the old `parseStrokes`, reused
for both the legacy array and each new-format layer's own `strokes`) already had per-stroke. A
store that ends up with zero valid layers (every layer entry malformed) falls back to a fresh
`createStore()` rather than an empty layer list, so there is always at least one layer to draw on.

**Index.html's own additions, kept deliberately small (C11):** a `#layers-toolbar` with one
"+ Layer" button and a `renderLayers()` function that rebuilds the row list from
`drawingController.getLayers()` after every layer action and after every `onTierOpened` --- no
pub-sub, just rebuild-on-demand, matching this project's own `populateTiers` convention. A
`#clear-tools-btn` (outside any per-kind toolbar, since "Clear tools" is explicitly cross-kind)
calls `chartTools.clearAll()` directly.

**U25 -- right-click selects the hand tool.** A bubble-phase (not capture-phase)
`"contextmenu"` listener on `#chart-area` calls `e.preventDefault()` and
`drawingController.selectHand()` (a new guarded method on the drawing controller). Investigated
rather than assumed whether this needed to be capture-phase or needed `stopPropagation()`: read the
vendored OpenSeadragon 4.1.1 source and confirmed its own `contextmenu` tracker never calls
`preventDefault`/`stopPropagation` unless a `contextMenuHandler` option is configured (nobody here
configures one) -- so a single bubble-phase listener is sufficient; recorded as agent memory
(`reference_openseadragon_contextmenu_no_default_preventdefault.md`) since it is the one native
event type this vendored build leaves entirely alone by default, unlike pointer/wheel events which
do need the capture-phase ordering `[[reference_openseadragon_sibling_dom_overlay_isolation]]`
already established. A right-click (`e.button !== 0` on a `"mouse"`-type pointer) is also now
ignored at the very start of both `chart-tools.js`'s `onPointerDownCapture` and `drawing.js`'s
`onPress`, so it never first grabs a tool or places a mark before the `contextmenu` event fires.

**Dead code removed, not carried forward, per the plan's own "Shape of the code" instruction:**
`clampCenter`, `reclampTool`, `boundingHalfExtent`, `rectHalfExtent` (no caller once clamping was
gone -- checked, not assumed: `grep`'d for any remaining reference before deleting), the whole
per-tool DOM element/`applyTransform`/`resizeRulerCanvas`/`canvasWidthPx`/`canvasHeightPx`/
`bodyOffsetX`/`bodyOffsetY` machinery, `tool.out`/`setOut`/`updateButtonState` (no more single
out-or-away toggle once instances replaced it).

**Files Changed** (this pass; see earlier sections for the first two passes):
- `raster-chart-viewer/static/chart-tools.js` (renamed from `glass-tools.js`, `git mv`, full
  rewrite) -- the per-kind instance registry, chart-space gesture arbitration, the shared
  `#tools-overlay` redraw loop, and terrain-keyed persistence (C9) generalised across every kind.
  Pure core now `pointInRect`/`moveToEnd` only (angle normalisation and viewport-clamping moved
  out/removed respectively).
- `raster-chart-viewer/static/ruler.js` -- rewritten for chart coordinates, the fixed 20 km tick
  list (U21), the chart-px/screen-px-floor handle radius (C6), and a `draw(ctx, project)` method
  replacing the old per-instance canvas/DOM wiring; instance **factory**, not a singleton
  `createController` closure holding one tool.
- `raster-chart-viewer/static/drawing.js` -- the layer-aware store (U24), migration, a
  `selectHand()` method (U25), and a non-primary-mouse-button guard in `onPress` (U25).
- `raster-chart-viewer/static/index.html` -- `#tools-overlay` canvas, `#layers-toolbar`,
  `#clear-tools-btn`, the `#chart-area` `"contextmenu"` listener, `renderLayers()`, and the
  `chartTools`/`rulerController` construction updated for the new manager API (no more
  `chartAreaElement` passed to `ruler.js`'s own `createController` -- it builds no DOM element of
  its own any more).
- `raster-chart-viewer/CLAUDE.md` -- Structure/Testing sections updated for the rename and the new
  module responsibilities.
- `.claude/agent-memory/implementer/reference_openseadragon_contextmenu_no_default_preventdefault.md`
  (new).

**Tests Added/Rewritten this pass:**
- `tests/js/chart-tools.test.mjs` (renamed, rewritten) -- 8 tests against `pointInRect` (inside,
  on-edge inclusive, outside, non-finite input) and `moveToEnd` (moves to end, already-last no-op,
  not-found returns false, identity not value).
- `tests/js/ruler.test.mjs` (rewritten) -- 23 tests: `normalizeAngleDeg` (kept, moved here from
  `chart-tools.js`'s first two passes), the new fixed `buildTickList` (shipped constants, an
  arbitrary length/step pair, degenerate input), `engravedEdgeLine` (unchanged, coordinate-
  agnostic, same numeric cases as before), `hitTestRuler` (the explicit `handleRadius` parameter,
  including a test that the same point hits or misses purely depending on the radius passed in --
  demonstrating it is threaded through, not a disguised constant), `rotateAboutHandle` (unchanged).
- `tests/js/drawing.test.mjs` (rewritten; not named in the plan's own test-impact list -- see the
  "Treating the plan's test-impact list as a hypothesis" note above) -- 38 tests: every pre-
  existing behavioural case re-expressed against the layer-aware store (via `Drawing.activeLayer`),
  plus new tests for `addLayer`/`selectLayer`/`setLayerVisible`/`listLayers` and `parseStore`'s
  migration/defensive-parse paths (legacy bare array, malformed layer entries, a stale
  `activeLayerId`, an all-malformed fallback to a fresh store).

**Checks, this pass** (`raster-chart-viewer/` only; no Python file changed):
- `node --check` on `static/chart-tools.js`, `static/ruler.js`, `static/drawing.js`, and the
  extracted inline script of `index.html`: pass.
- `node --test tests/js/*.test.mjs`: pass, 69/69 (8 `chart-tools.test.mjs` + 38
  `drawing.test.mjs` + 23 `ruler.test.mjs`, each counted by `grep -c '^test(' <file>`).
- `ruff format --check src tests`, `ruff check src tests`, `mypy src`, `pytest tests -q`: all pass
  (55 passed, unchanged) -- run anyway per the subproject's own verification rule, even though no
  Python file changed this pass.
- `.claude/scripts/fast-tests.sh raster-chart-viewer`: pass (smoke + 1 targeted file, 13 passed).

**Notable discovery, process**: this subproject's worktree had no `.venv` at all (gitignored, not
copied into a fresh worktree) -- a fresh one was created and used for the Python checks above
before noticing existing agent memory (`feedback_worktree_no_venv.md`,
`feedback_worktree_missing_venv.md`) recommends invoking the *main checkout's* venv binaries by
absolute path instead, since it is cheaper and the two trees share the same pinned dependency
versions by construction. The created venv was left in place (gitignored, confirmed via
`git check-ignore`, and `rm -rf` is denied by this session's auto-mode policy) rather than removed;
it does not appear in `git status` and was not staged. Flagging for whoever next works in this
worktree, and as a reminder to search agent memory for "venv" before creating one, not after.

### Fourth pass: touchpad two-finger scroll pans instead of zooming (2026-12-09 feedback)

Live feedback, `docs/acceptance/2026-12-08-rc3-tools-on-map-feedback.md` "Touchpad (2026-12-09)":
*"two finger scroll gesture (mac touchpad) must pan the map, not zoom"*. Reading: a two-finger
scroll pans in both axes following the fingers (no extra momentum beyond the OS's own inertial
wheel events); a touchpad pinch (`ctrlKey` on the wheel event, every browser tested) and an
ordinary mouse wheel keep zooming, unchanged.

**New file, `static/wheel-pan.js`**, same two-layer shape as `drawing.js`/`chart-tools.js`/
`ruler.js`: a pure, DOM-free classification core (`looksLikeTouchpadSample`,
`classifyWheelSample`), `node --test`-covered; a thin `attach(options)` wiring layer, built only
when `document`/`window` exist, binding one capture-phase `wheel` listener on `#chart-area`.

**Why a capture-phase `wheel` listener, not OpenSeadragon's own `canvas-scroll` event**: read
directly from the vendored source, OpenSeadragon 4.1.1's own wheel handling throttles at
`minScrollDeltaTime` (default 50ms) -- a wheel event arriving sooner than that after the last
*processed* one never even raises `canvas-scroll`; the delta is dropped outright, not merged into
the next one. A touchpad's own wheel events commonly arrive faster than that, so panning off
`canvas-scroll` would feel choppy. A capture-phase listener on `#chart-area` (the same ancestor,
same reasoning, `chart-tools.js`'s own pointer listeners already use -- "capture phase on an
ancestor runs first, structurally", verified against the vendored source during RC-3's multitouch
fix) sees every raw event. Only the branch classified as pan calls `preventDefault`/
`stopPropagation`; the zoom branch (mouse wheel, pinch) is left completely untouched and falls
through to OpenSeadragon's own handling exactly as before -- "a mouse wheel still zooms, as now"
and "a pinch still zooms" needed no code at all, only this new code's absence on that branch.
Written up as a reusable finding:
`.claude/agent-memory/implementer/reference_openseadragon_canvas_scroll_throttle_vs_capture_wheel.md`.

**The heuristic** (`looksLikeTouchpadSample`, checked in this order, each a known failure case of
the one before it):
1. `deltaMode !== 0` (not `DOM_DELTA_PIXEL`) -- never touchpad. Some Linux/Firefox configurations
   report a touchpad in `DOM_DELTA_LINE` too, which this misreads as a mouse wheel (no live
   coverage for this; flagged for the live test).
2. a non-zero horizontal delta -- always touchpad. A mouse with its own horizontal wheel, or a
   Shift+wheel horizontal-scroll emulation, also lands here and pans rather than zooms -- treated
   as acceptable ("follow the input axis"), not a misread.
3. a fractional vertical delta -- always touchpad; a physical notch cannot produce one.
4. an integer vertical delta with the legacy `wheelDeltaY` available (Chrome/Safari only) --
   touchpad only when it is not an exact multiple of 120 (the "one notch" unit).
5. an integer vertical delta with no `wheelDeltaY` (Firefox, always) -- read as mouse-wheel on
   this sample alone. Known failure case: a dead-vertical touchpad scroll's very first sample, on
   Firefox, before any horizontal or fractional component appears, can misclassify as a zoom tick
   -- in practice a two-finger scroll is very rarely perfectly vertical from its first sample, and
   the latch (below) catches every later sample in the same gesture regardless.

`classifyWheelSample` adds the two stateful pieces: `ctrlKey` always zooms (a pinch) and never
feeds the latch; otherwise a 250ms latch (`TOUCHPAD_LATCH_MS`, first cut, chosen to bridge a gap
between same-gesture samples without reaching into a separate gesture) remembers "this was
touchpad" so one ambiguous sample mid-gesture (case 5 above, recurring) inherits the gesture's own
kind instead of splitting the pan.

**Pan direction**: `viewport.deltaPointsFromPixels(new OpenSeadragon.Point(deltaX, deltaY))` then
`viewport.panBy(delta, true)` (immediately) -- the same pixel->viewport conversion OpenSeadragon's
own arrow-key panning uses (`pixelsPerArrowPress`), applied with no sign flip since a wheel
event's deltaX/deltaY already matches a native scrollable element's scrollLeft/scrollTop delta
convention, which is what "follows the fingers like a native scroll" means here.

**Files changed this pass**: `static/wheel-pan.js` (new), `static/index.html` (script tag,
`PetrobrainWheelPan.attach(...)` call), `tests/js/wheel-pan.test.mjs` (new, 15 tests).

**Checks, this pass**:
- `node --test tests/js/*.test.mjs`: pass, 84/84 (69 pre-existing + 15 new).
- `node --check static/wheel-pan.js`, and the extracted inline script of `index.html`: pass.
- `ruff format --check src tests`, `ruff check src tests`, `mypy src`, `pytest tests -q` (main
  checkout's venv, by absolute path, per the memory noted in the previous pass -- no Python file
  touched this pass): all pass, 55 passed, unchanged.
- `.claude/scripts/fast-tests.sh raster-chart-viewer` could not run in this worktree (no
  `.venv/bin/pytest` here, and none on `PATH`) -- the full Python suite above was run directly
  instead, with no regression. No security or performance pass (per the task brief; this is a
  self-contained client-side gesture fix with no new dependency or data path).

**Known failure cases, carried into the heuristic's own comment too** (for the live test to
watch for): a touchpad configured to report `DOM_DELTA_LINE` (uncommon, mostly Linux) reads as a
mouse wheel; a genuine mouse wheel whose driver emits fractional or non-120-multiple
`wheelDeltaY` steps (unusual, but exists on some gaming mice with "smooth scroll") reads as
touchpad and pans instead of zooming.

### Fifth pass: end circles rescaled, default ruler, tools config file, numbers at major ticks (2026-12-08/09 feedback) — written by the Reviewer from the commits, `implementation.md` not updated when these landed

**Note on provenance:** the four commits below (`7a096c8a`, `cafea656`, `3d4b09d2` + `d189b675`,
`452917fe`) were authored directly (Simon Götz, Claude Opus 5.5 co-author) and never touched this
file — unlike the "Fourth pass" above (`c9d5a001`, same author, same day) which did. This section
is backfilled at `review-4.md`'s request, from the commits and `docs/acceptance/2026-12-08-rc3-
tools-on-map-feedback.md`, not from a contemporaneous implementer note. Chronologically these four
interleave with the Fourth pass (wheel-pan): C6's removal (23:58) came first, then this pass's
U26 (00:14), then wheel-pan's own implementation (00:21), then this pass's U27 (00:28-00:29), then
this pass's number labels, hours later (11:25) — see `git log --format='%H %ad %s' f15592fa..452917fe`
for the exact order.

**C6 removed (`7a096c8a`):** live feedback, *"The yellow 'drag here' cirles stay fixed size on
screen -> must scale with zoom, they are part of the ruler."* The end-handle radii's screen-px
floor (`HANDLE_HIT_RADIUS_FLOOR_PX`/`HANDLE_DRAW_RADIUS_FLOOR_PX`, and the `effectiveRadiusChartPx`
helper that mixed it with the chart-px nominal size) is deleted outright — `hitTestRuler`'s
`handleRadius` parameter and the draw-time radius are now bare chart-px constants
(`HANDLE_HIT_RADIUS_CHART_PX`/`HANDLE_DRAW_RADIUS_CHART_PX`), so a handle scales with the chart
exactly as the body already does, with no floor at any zoom. Files: `static/ruler.js` only (no
test changes this commit — the removed floor had no dedicated test to update).

**U26, default ruler 10 km / 500 m minor / 1 km major (`cafea656`):** live feedback, *"let's set a
default ruler for now: length 10 km, minor tick every 500m, major tick every 1 km"*, replacing
U21's 200 km/20 km first cut. `RULER_LENGTH_KM`/`RULER_TICK_STEP_KM` become 10/0.5;
`RULER_WIDTH_CHART_PX` drops from 150 to 48 chart px (kept proportionate to the new, much shorter
length) and the handle radii are re-derived as fractions of it. `buildTickList` gains a third
parameter (at this commit, `majorEvery`, an every-Nth-minor-tick count) so a tick can carry
`major: true` for the new thicker major mark. Files: `static/ruler.js`,
`tests/js/ruler.test.mjs` (the fixed-ruler test rewritten for the new constants and the
`major` flag).

**U27, tools config file (`3d4b09d2`, plan note `d189b675`):** live feedback, *"we need a config
file for the tools / rulers: lenght, major tick interval, minor tick interval / just pick the
first configured ruler until support for many exist / no others yet."* New
`static/tools-config.json` (`{"rulers": [{"name", "length_km", "major_tick_km",
"minor_tick_km"}]}`), fetched once at page load (`index.html`, no cache) and applied via a new
`rulerController.setConfig(config)`. `ruler.js` gains `rulerSpecFromConfig(config)`: validates the
first entry's three fields are finite numbers with `minorTickKm <= majorTickKm <= lengthKm <=
RULER_MAX_LENGTH_KM (2000)`, `minorTickKm >= RULER_MIN_TICK_KM (0.05)`, and no more than
`RULER_MAX_TICKS (4000)` minor ticks; an invalid or missing file falls back to
`DEFAULT_RULER_SPEC` (U26's 10/1/0.5) with a console-logged reason. `buildTickList`'s third
parameter is reworked from U26's index-counted `majorEvery` to an absolute `majorStepChartPx` (a
tick is major when its offset is within 0.1% of a minor step of a multiple of the major step),
since a configured major/minor pair need not divide evenly. A ruler already on the chart (session
storage) keeps its own stored length and re-renders with whatever ticks the newly-loaded config
specifies; a freshly-added instance takes the configured length. `chart-tools.js` gains one new
exported method, `redraw()`, so the config's arrival (a change the viewport itself never signals)
can still force a repaint. Files: `static/ruler.js`, `static/chart-tools.js`,
`static/index.html`, `static/tools-config.json` (new), `raster-chart-viewer/CLAUDE.md`,
`tests/js/ruler.test.mjs` (new tests for `rulerSpecFromConfig`, including one that parses the
actual shipped `tools-config.json`).

**Numbers at major ticks (`452917fe`):** live feedback, *"draw numbers at major ticks."* New pure
function `tickLabelKm(offsetChartPx)`: km from the ruler's 0 end, rounded to the metre so float
chart-px steps (e.g. 15.625) print cleanly, trailing zeros dropped via `String(Number)`. Drawn only
at `major: true` ticks, in a chart-px font size (`LABEL_HEIGHT_CHART_PX`, a fraction of the ruler's
width) that scales with the ruler like every other mark on it; skipped below
`LABEL_MIN_SCREEN_PX` (6 px) on screen so it never degrades into unreadable dense scribble at a
heavy zoom-out — the ticks themselves still draw at that point. The two end-handle circles are now
drawn before the ticks/labels (previously after), purely so the "0"/far-end numbers that sit near
them stay legible on top. Files: `static/ruler.js`, `tests/js/ruler.test.mjs` (new
`tickLabelKm` tests).

**Checks** (reconstructed by the Reviewer against `452917fe`, the state after all four commits):
- `node --test tests/js/*.test.mjs`: 90/90 pass.
- `ruff format --check src tests`, `ruff check src tests`, `mypy src` (strict), `pytest tests -q`:
  all pass, 55 passed — no Python file touched across these four commits.
- No new dependency, no server-side code change (`tools-config.json` is served by the existing
  static-file path; `.json` was already a recognised content type).

**Not done in this pass, flagged by `review-4.md`:** `raster-chart-viewer/CLAUDE.md`'s own
Structure/Testing sections, updated for U27 in `3d4b09d2`, still never gained an entry for
`static/wheel-pan.js` (added the same day, `c9d5a001`) — see `review-4.md`'s required fixes.

### Snap stage: marker-snap-to-ruler-edge (`plans/rc3-chart-measuring/snap-spec.md`)

Built `snap-spec.md` (S1-S5) exactly: a marker stroke that starts within half the ruler's width of
its ticked edge, between the ends, is drawn as the straight segment along that edge from the start
point's projection to the current point's projection (S3); it leaves to freehand once the pointer
is more than one ruler width from the edge or its projection passes either end, and never re-snaps
within the same stroke (S4); nearest ticked edge wins among several rulers (S2); mouse, pen and one
finger alike (S5, unaffected -- the new logic is pointer-type-agnostic, same as the existing press
handling).

**The four pure-function primitives the plan asked for, split by who owns the aggregation they
feed, not bundled into one new module:**

- **`chart-tools.js`** (new: `projectPointOnSegment`, `distanceToEdge`, `pickNearestEdge`,
  `{x, y}`-point convention) owns "pick the nearest edge among several rulers" (S2) because it
  already owns the only thing that can aggregate across tool *instances* -- the private `tools`
  array `findHit` already walks the same way. `findNearestSnapEdge(chartPoint)` (new manager
  method) calls each enabled instance's own `snapEdge()` (if it has one) and reduces the resulting
  candidate list through `pickNearestEdge`. This is the "narrow interface" the plan asked for:
  drawing.js never sees a ruler's `center`/`angleDeg`/`lengthPx`, only `{edge, snapDistancePx,
  leaveDistancePx}`.
- **`drawing.js`** (new: `projectPointOnSegment`, `distanceBetweenPoints`, `snapStateFromCandidate`,
  `advanceSnap`, `setSnappedEndpoint`, `[x, y]`-point convention) owns the snap **state machine**
  (S2-S4: snapped -> freehand, never back) because it owns the stroke's own lifecycle. `advanceSnap`
  is reused for the very first point too (not a separate "begin" function): calling it with the
  freshly-built `{snapped: true, edge, leaveDistancePx}` state and the raw press point both
  re-confirms the candidate still qualifies and produces the start point's own projection (S3) in
  one call, since `pickNearestEdge` already guaranteed "between the ends and within
  `snapDistancePx`" and `snapDistancePx <= leaveDistancePx` always (ruler.js's own invariant, see
  below) -- so that first call can never itself trigger a leave.
- **`projectPointOnSegment`/the perpendicular-or-nearest-end distance it feeds are duplicated
  between the two modules, not shared via a cross-module `require`** -- the same convention
  `ruler.js`'s own `normalizeAngleDeg` comment already states ("each pure-core module stays
  self-contained... no cross-module `require` assumed in the browser"), applied here to a second
  small geometry primitive. The two copies differ only in point representation
  (chart-tools.js: `{x, y}`; drawing.js: `[x, y]`, matching each module's own pre-existing
  convention for a stroke/tool point) -- confirmed by reading both call sites, not assumed.

**The ruler-body-vs-marker-snap priority conflict** (plan's own explicit "decide and state how
this interacts" ask): the snap band overlaps the ruler body on the ticked-edge side, and
`chart-tools.js`'s `onPointerDownCapture` is the single decision point that would otherwise read a
body press as "move the ruler" before drawing.js ever sees the event (capture phase on
`#chart-area`, ahead of OpenSeadragon's own `canvas-press`). **Decision: while a marker colour is
selected (not "hand" mode) and the point is within *any* enabled tool's own snap band, a body
press is left untouched** (no gesture started, no `stopPropagation`) so it falls through to
drawing.js's own `onPress` -- exactly the same fall-through path a press that misses every tool
already took before this stage. Outside the snap band, or in hand mode, a body press still moves
the ruler, unchanged. This needed a new cross-module query in the other direction:
`drawingController.isMarkerActive()` (true while `state.enabled && state.mode !== "hand"`), wired
into `chartTools`'s own `createManager({..., isMarkerActive: ...})` option. **Not extended to the
end-handle zone**: dragging a handle still always rotates its tool, snap band or not -- not asked
for otherwise, and the handles are small enough (12 chart px hit radius against a 24 chart px snap
band) that this was judged unlikely to matter in practice; flagging here rather than silently
deciding it.

**The circular construction dependency this created, and how it was resolved without reordering
anything else:** `chartTools` needs `drawingController.isMarkerActive` and `drawingController`
needs `chartTools.findNearestSnapEdge` -- but `index.html` had always constructed
`drawingController` first. Resolved with a forward declaration (`var drawingController;` before
`chartTools` is built, assigned after) rather than restructuring either controller's own
construction order relative to `rulerController`'s: the closure passed to `chartTools` as
`isMarkerActive` reads `drawingController` by reference, and since the whole page script runs
synchronously to completion before any real pointer event can fire, the forward reference is
always resolved by the time it is actually called.

**Why `setSnappedEndpoint` replaces rather than appends while snapped (S3's literal wording):**
"the straight segment along the edge from the start point's projection to the current point's
projection" is a single two-point line recomputed on every move, not an accumulating polyline --
so the stroke's `points` array stays at exactly 2 ([start projection, current projection]) for as
long as the stroke is snapped, with no point-thinning (there is nothing to thin: the second point
is replaced, not added). The one move that triggers leaving calls `setSnappedEndpoint` one last
time with the **raw** pointer position (not a projection) -- this is what "joined to the snapped
segment" (S4) means concretely: the freehand continuation's first point is exactly where the
snapped segment's own second point ends up, with no gap or jump, and every later move falls through
to the pre-existing `appendPoint`/point-thinning path unchanged.

**Snap/leave distances are the two named, first-cut constants the plan asked for**
(`SNAP_DISTANCE_WIDTH_FRACTION = 0.5`, `LEAVE_DISTANCE_WIDTH_FRACTION = 1`, `ruler.js`), each a
fraction of the ruler's own `RULER_WIDTH_CHART_PX` rather than a bare literal, via
`snapDistancesForWidth(widthChartPx)` -- a pure function, tested directly (`snapEdge()` itself, the
thin closure combining this with `engravedEdgeLine`, lives in the DOM-gated factory alongside
`hitTest`/`handleDrag`/`draw`, which are likewise not separately unit-tested; same convention as
every other per-instance method in this file). **Cross-field invariant, not enforced in code,
flagged per the project's own "say so even if you do not guard it" rule for coupled tuning
constants:** `snapDistancePx <= leaveDistancePx` must hold for `advanceSnap`'s reuse-for-the-first-
point trick above to be correct (a candidate that passed `pickNearestEdge`'s own `<=
snapDistancePx` check must not immediately read as "beyond `leaveDistancePx`"); true today because
both are derived from the same `RULER_WIDTH_CHART_PX` with fractions `0.5 <= 1`, but would silently
break `advanceSnap`'s very first call if either fraction were ever retuned independently without
preserving the ordering.

**Not reachable from the live DCS instrument this stage, flagged for whoever tunes it live:** the
handle-vs-snap-band interaction above, and whether "more than one ruler width away" (a fixed
multiple of the ruler's own current width, which itself scales with the chart and is independent
of zoom) feels right once actually drawn on a moving/zooming chart -- the plan's own "first cuts to
tune live" framing already expects this.

**Files changed this pass**: `static/chart-tools.js` (the three new pure geometry functions,
`findNearestSnapEdge`, the body-press carve-out in `onPointerDownCapture`, the `isMarkerActive`
option), `static/ruler.js` (`SNAP_DISTANCE_WIDTH_FRACTION`/`LEAVE_DISTANCE_WIDTH_FRACTION`,
`snapDistancesForWidth`, the per-instance `snapEdge()`), `static/drawing.js` (the five new pure
functions, `state.snap` lifecycle wiring through `onPress`/`onDrag`/`onRelease`/
`onTouchPointerDown`/`onTierOpened`, the `isMarkerActive()` controller method, the
`findNearestSnapEdge` option), `static/index.html` (the forward-declared `drawingController` and
the two new cross-module options), `raster-chart-viewer/CLAUDE.md` (Structure/Testing sections),
`tests/js/chart-tools.test.mjs` (+11: `projectPointOnSegment`, `distanceToEdge`, `pickNearestEdge`),
`tests/js/ruler.test.mjs` (+6: `snapDistancesForWidth`), `tests/js/drawing.test.mjs` (+15: the
duplicated geometry primitives plus the state machine and `setSnappedEndpoint`).

**Tests, counted by `grep -c '^test(' <file>`:** `chart-tools.test.mjs` 19, `ruler.test.mjs` 31,
`drawing.test.mjs` 54, `wheel-pan.test.mjs` unchanged at 15. Total 119.

**Checks, this pass** (`raster-chart-viewer/` only; no Python file touched):
- `node --check` on every `static/*.js` file and the extracted inline script of `index.html`: pass.
- `node --test tests/js/*.test.mjs`: pass, 119/119.
- Two counterfactual probes run and restored by checksum (not by eye), per this project's own "a
  counterfactual is evidence only if you ran it" norm: removing `pickNearestEdge`'s own
  `proj.clamped` exclusion failed exactly `pickNearestEdge excludes a candidate whose projection
  falls past either end...` (18 pass / 1 fail) with every other test unaffected; removing
  `advanceSnap`'s equivalent check failed exactly `advanceSnap leaves (freehand) once its
  projection passes either end...` (53 pass / 1 fail). Both files' `shasum` matched their
  pre-perturbation value after restoring.
- `ruff format --check src tests`, `ruff check src tests`, `mypy src`, `pytest tests -q`: all pass,
  55 passed, unchanged -- no Python file touched this pass (the main checkout's `.venv` was used by
  absolute path, per `feedback_worktree_no_venv.md`/`feedback_worktree_missing_venv.md`; this
  worktree has none, as the Third pass above already found).
- `.claude/scripts/fast-tests.sh raster-chart-viewer` could not run in this worktree for the same
  reason the Fourth pass already hit (no `.venv/bin/pytest` here); its own fallback to `command -v
  pytest` additionally mis-resolves to a doubled path (`"$ROOT/$PYTEST"` when `$PYTEST` is already
  absolute) when `PATH` is pre-populated with the main checkout's venv -- confirmed by running the
  equivalent `pytest --collect-only` directly, which collects all 55 tests cleanly. Not fixed here
  (a script bug, out of this feature's scope); flagging since the next implementer in a fresh
  worktree will hit the same thing.
- No security or performance pass, per the task brief (client-side gesture/geometry addition, no
  new dependency or data path, mirroring the Fourth pass's own scoping reason).

### Harppi stage: the drawing compass (`plans/rc3-chart-measuring/harppi-spec.md`)

Built the harppi (H1, H3-H8; H2 is superseded by H7, the wheel is no longer used per H5/U18) as a
new `static/harppi.js`, shaped like `ruler.js` (a pure, Node-tested core plus a DOM/chart-tools
wiring layer), registered with the existing `chart-tools.js` manager -- its own toolbar button,
several instances, add/remove-by-drag-onto-the-button, "Clear tools", sessionStorage persistence,
all for free from that manager, exactly per plan.md's U17/U22/U23 (the "Second-order effect" the
ruler stage's own plan called out: harppi needing no new structural work from chart-tools.js).

**Storage: needle = `center`, bearing = `angleDeg`, spread = `lengthPx`.** The marker and the hinge
are never stored -- both are derived every time from these three fields plus the arm length, the
same way the ruler derives its own end points from `center`/`lengthPx`/`angleDeg`. This let the
needle-drag (H6: "move the whole harppi") reuse chart-tools.js's existing generic "body" gesture
completely unchanged -- no harppi-specific code was needed for it at all.

**Arm length is derived, not configured or stored**: `armLengthKm = maxSpreadKm / 1.6`
(`ARM_LENGTH_SPREAD_MARGIN`, harppi.js). A fixed-arm isoceles triangle (hinge at the apex, needle/
marker at the base) can only reach a base strictly under `2 * armLengthKm`; the 1.6 margin keeps
the configured maximum spread 25% inside that ceiling, so the hinge sits at about 0.375 of the
spread above the needle-marker line even fully open, rather than flattening toward degenerate --
derivation and the exact height left at max spread are in the constant's own comment. Read live
from the current `tools-config.json`-derived spec on every hit-test/drag/draw call, not baked into
an instance at construction, mirroring how the ruler's own tick list already updates live while its
length stays fixed per-instance ("existing harppis keep their own spread and take the new arm
length," by direct analogy to the ruler's own U27 precedent).

**Four hit zones, needed chart-tools.js's gesture dispatch generalised (two small, generic
changes, not harppi-specific):**
- A tool's `handleDrag` now receives the *whole* hit-test zone object (`{zone: "handle", end: 0 |
  1}` for the ruler; `{zone: "handle", part: "marker" | "pivot" | "hinge"}` for the harppi), not
  just the ruler's own `end` index -- `ruler.js`'s `handleDrag` changed its one line accordingly
  (`zone.end` in place of the bare parameter), the only edit that file needed.
- `handleDrag`'s return value may now also carry `lengthPx`, applied by the manager alongside
  `center`/`angleDeg` if present (the hinge-drag zone is the only one that uses this; the ruler's
  own `rotateAboutHandle` never returns it, so this is a no-op for the ruler).
- Two new optional per-instance hooks, `handleDragStart(zone)`/`handleDragEnd(zone)`, fire once
  each as a "handle" gesture starts/ends (including when a second pointer landing abandons one,
  U18) -- the harppi's own marker-end drag uses these to open/close its stroke; the ruler defines
  neither, so it is unaffected.
- The gesture mode the manager previously called `"rotate"` is now called `"handle"` (generic --
  not every "handle" zone rotates; the hinge zone changes spread). Not reachable from `node --test`
  either before or after (the manager's own gesture dispatch is DOM-gated, same as every other
  per-instance method in `ruler.js`/`harppi.js`), so this rename needed no test changes.

**The narrow interface into `drawing.js`** the plan asked for (not reaching into its stroke/layer
internals): three new guarded pass-throughs on `drawingController`, `beginExternalStroke(point)`/
`extendExternalStroke(point)`/`endExternalStroke()`, each a thin wrapper around the same
`beginStroke`/`appendPoint` pure core a pointer-driven stroke uses, onto the *active* layer in the
*currently selected* colour -- so Undo/Clear and persistence treat the harppi's arc exactly like
any other stroke, per the task's own requirement. `extendExternalStroke` skips `appendPoint`'s
point-thinning (passes `null` screen points, which that function's own comment already documents
as the skip-thinning path) since the caller already paces one point per real pointer-move event.
Also added `selectedMarkerColor()` (returns the selected colour, or `null` in hand mode) for the
marker tip's own look (H4); `isMarkerActive()` already existed from the snap stage and is reused
as-is for deciding whether a marker-end drag draws at all.

**Hinge-drag-sets-spread mapping (H5), the one the spec asked to "state the mapping you choose":**
dragging the yellow hinge circle reads the pointer's perpendicular distance from the
needle-marker *line* (not the segment -- `toLocalFrame`'s own local `y`, negated to match the
fixed side the hinge is always drawn on), clamps it into `[0, armLengthPx]` (sane values: past
either extreme clamps to the nearest reachable spread rather than going imaginary), and maps that
height back to a spread via the isoceles triangle's own inverse (`2 * sqrt(armLengthPx^2 -
height^2)`) -- `hingeDragSpreadPx`. The caller then snaps the result to the configured step and
clamps into `[spreadStepKm, maxSpreadKm]` (`snapSpreadKm`) -- a minimum of one step, not zero,
since a zero-spread harppi is a degenerate (marker-on-needle) triangle. The bearing (`angleDeg`) is
untouched by a hinge drag; only the spread changes, matching "sets the spread with the needle
fixed."

**The bow's engraved scale**: drawn as a *fixed* arc (the full configured range is always
engraved, like a real compass's printed quadrant, not redrawn to the current opening), with tick
marks at the angle `apexHalfAngleRad(tickSpreadKm, armLengthKm)` either side of the bisector
direction -- so the *current* marker arm, whose own angle is exactly that same function of the
*current* spread, naturally points at the tick matching its own reading, with no separate
indicator needed. **Caught and fixed before committing** (this project's own "say what would make
it false, then check" rule): the module comment first asserted the marker arm sits at
`bisector + apexHalf`, assumed by symmetry rather than derived. Computing it directly (`node -e`
against the real `hingePoint`/`markerPoint`/`bisectorAngleRad` functions, not by hand) showed the
opposite -- **needle arm = bisector + apexHalf, marker arm = bisector - apexHalf**, for every
bearing tested (0°, 37°, 90°, 181°, 300°, off-origin needle). The draw() code's "label only the
marker side" condition was on the wrong sign (`sign > 0` instead of `sign < 0`) until this was
checked; fixed, and the relationship is now a standing test
(`"needle arm sits at bisector + apexHalf, marker arm at bisector - apexHalf, for several
bearings"`) rather than a comment nobody re-derives.

**H3 (two-finger touch: one finger on the needle, one on the marker, sets the spread) is not
implemented**, per the task's own "otherwise say so and leave touch using the hinge circle":
chart-tools.js's gesture model is single-pointer by construction (U18 -- a second pointer landing
abandons whatever gesture is in progress, deliberately, so a pinch/pan is never mistaken for a
tool drag), and a genuine two-pointer combined gesture for one specific tool kind would mean
special-casing the shared manager's press-priority arbitration. Touch sets the spread with the
yellow hinge circle (H5), the same as the mouse -- no touch-specific code was needed.

**A pre-existing, unchanged latent interaction, now also reachable through the harppi**: the
snap-stage's marker-vs-ruler-body priority carve-out (`chart-tools.js`'s `onPointerDownCapture`,
"while a marker colour is selected and the point is within *any* enabled tool's own snap band, a
body press is left untouched") checks `hit.zone.zone === "body"` without checking *which* tool was
hit -- the harppi's needle zone is also `"body"` (reused deliberately, see above), so a needle that
happens to sit within a *ruler's* snap band would, like a ruler's own body in the same spot already
did before this stage, fall through to drawing.js instead of being grabbed. Not a regression (the
same latent behaviour already existed for two overlapping rulers); flagging per the task's own
"narrow interface... design it" ask, since it is the one place the harppi's reuse of the `"body"`
zone name has a visible, if minor, consequence.

**Config (H8)**: `static/tools-config.json` gained `"harppis": [{"name", "max_spread_km",
"spread_step_km"}]`, validated by `harppiSpecFromConfig` with the same fallback-and-console-warn
posture as `rulerSpecFromConfig`; shipped with the task's own first cut, `{"name": "40 km",
"max_spread_km": 40, "spread_step_km": 0.5}`. The existing `rulers` entry is unchanged.

**Files changed**: `static/harppi.js` (new -- the module itself), `static/chart-tools.js` (the
gesture-dispatch generalisation above; no new exported pure function, only the DOM-gated
manager's own dispatch logic, matching the convention that per-instance gesture handling is not
separately unit-tested), `static/ruler.js` (`handleDrag`'s one-line signature change),
`static/drawing.js` (`beginExternalStroke`/`extendExternalStroke`/`endExternalStroke`/
`selectedMarkerColor`, each a thin guarded pass-through, no change to any existing method),
`static/index.html` (the `#harppi-toolbar` div, the `<script src="harppi.js">` tag, constructing
`harppiController` with its five narrow-interface options, wiring `setConfig`/`onTierOpened`
alongside the ruler's own), `static/tools-config.json` (the new `harppis` entry),
`raster-chart-viewer/CLAUDE.md` (Testing/Structure sections), `tests/js/harppi.test.mjs` (new, 51
tests).

**Tests, counted by `grep -c '^test(' <file>`:** `harppi.test.mjs` 51 (new),
`chart-tools.test.mjs` 19, `ruler.test.mjs` 31, `drawing.test.mjs` 54, `wheel-pan.test.mjs` 15 (all
four unchanged). Total 170.

**Checks, this pass** (`raster-chart-viewer/` only; no Python file touched):
- `node --check` on every `static/*.js` file and the extracted inline script of `index.html`:
  pass.
- `node --test tests/js/*.test.mjs`: pass, 170/170.
- Three counterfactual probes run and restored by checksum (not by eye): swapping the hit-test
  priority of the hinge circle and the broader pivot zone (the one real overlap in the design --
  both are centred on the hinge point) failed exactly `hitTestHarppi hits the hinge circle (highest
  priority)` (50 pass / 1 fail); reversing `hingeSideUnit`'s sign (the error this project's own
  "say what would make it false" check actually caught, see above) failed six tests spanning the
  geometry, the arm-angle relationship test, and two hit-test zone tests (45 pass / 6 fail); a
  third probe (swapping the hinge/marker priority order) produced no failures, which on inspection
  is correct rather than a test gap -- the hinge-to-marker distance is always exactly the arm
  length by construction, and both zones' hit radii are small fractions of that same arm length, so
  the two can never actually overlap at any configured spread, meaning their relative priority
  order is unobservable and the swap is a no-op. `shasum static/harppi.js` matched its
  pre-perturbation value after each restore.
- `ruff format --check src tests`, `ruff check src tests`, `mypy src` (strict), `pytest tests -q`:
  all pass, 55 passed, unchanged -- no Python file touched this pass (the main checkout's `.venv`
  was used by absolute path, per `feedback_worktree_no_venv.md`; this worktree has none, as every
  prior pass in this file already found).
- No security or performance pass, per the task brief (client-side gesture/geometry addition, no
  new dependency or data path, mirroring every prior pass's own scoping reason).

**Not reachable from the live DCS instrument this stage, flagged for whoever tunes it live:** every
first-cut geometry constant (the 1.6 arm-length margin, the four hit-radius fractions, the bow
radius and tick-length fractions, the major-tick-every-10-steps count) is tuned by eye against the
derived numbers alone, not against an actual rendered harppi on a moving/zooming chart -- the
plan's own "look later"/"first cuts to tune live" framing already expects this, same as every
first-cut constant the ruler stage shipped with.

### Harppi stage, live-feedback passes (2026-12-09)

After the first build (above), the user live-tested on `feature/rc3-harppi` and the following
landed, one commit each, all recorded with the user's own words in `harppi-spec.md` (H9–H16) or
`plan.md` (U28–U32); 203 Node tests at the end.

- **H9** hinge circle sets the spread along the needle-marker line (x/y swapped per feedback).
- **H10/H11** smaller bow numbers outside the bow; ticks and numbers on the marker side only, arc
  kept full width; minor ticks hidden below 3 screen px.
- **H12 + U28** `label_size_km` for harppi and ruler; ruler `width_km`, harppi `arm_length_km`
  (>= 0.55 x max spread) and `bow_radius_km`, all km on the map, each validated with a
  whole-tool fallback. The earlier cap of the bow numbers at half the major-tick gap was removed
  (it undercut every configured size, so the setting had no visible effect).
- **U29** `tools-config.json` documents its own fields in a block comment; new
  `static/config-comments.js` strips comments before parsing.
- **H13/H14** harppi `minor_tick_km` and `major_tick_km` (numbers on majors only), kept separate
  from the snap step `spread_step_km`; either of step / minor may be left out and takes the other.
- **H15** Shift + drag on the pen end: pen end follows the pointer, needle fixed, spread
  unsnapped; the pen is lifted while Shift is held. Review fix: releasing Shift mid-drag puts the
  pen down again (a fresh stroke) instead of leaving it lifted for the rest of the drag.
- **H16** Shift + drag on the needle: pen end fixed, needle follows (grab offset kept).
- **U30** a ruler end's yellow circle rotates about the other end's scale-side corner (0 / max).
- **U31** Shift + drag on the ruler body rotates about the far end's scale corner; Shift is read
  live, so it can be pressed or released mid-drag. Generic `shiftDragStart`/`shiftDrag` hooks in
  `chart-tools.js`, reused by H16.
- **U32** Cmd-Z / Ctrl-Z = the Undo button (not mid-stroke, not in text fields).

Touch versions of H15/H16/U31 are TBD by the user.

## Harppi look and click redesign stage (2026-12-09)

Built in the main loop from the user's live feedback on `feature/rc3-harppi-look`, recorded in
`harppi-spec.md` (H17-H24) and `plan.md` (U33); merged as `b640b2fc`.

- **H17** the harppi drawn as a real drawing compass: tapered arms with width, needle point, pen
  in a clamp, hinge block and grip. **H18** the scale arc over the arms, a red reading index on
  the pen arm. **H19** no handle circles.
- **H20** every part is a grab target, all drags grab-relative: needle arm moves; pen arm swings
  about the needle; pen draws in the selected colour. **H21** Shift-drags solve spread and bearing
  so the grabbed arm spot stays under the cursor (`solveArmSpotDrag`).
- **H22** the pen repaints when the drawing colour changes. **H23** the scale sits on a metal
  band; ticks shortened. **H24** the band is grabbable and only moves (Shift refused).
- **U33** pen colour keys 1/2/3 from `tools-config.json` `keys`; a focused `<select>` no longer
  blocks keys. The live "keys do nothing" report was the Vimium extension (documented in the
  config file).

## Compass rose stage (2026-12-09)

Built in the main loop on `feature/rc3-compass-rose` from `compass-rose-spec.md` R2-R5.

- New `static/rose.js` (pure core + chart-tools wiring, ruler.js's shape): a tinted clear disc on
  the chart, radius from `tools-config.json` `roses[0].radius_km` (default 10 km), number size
  `label_size_km` (default 0.6 km, at most radius / 6). Ticks every 1/5/10 deg, numbers every
  10 deg with N/E/S/W, centre cross; ticks and numbers drop out below a readable on-screen size.
- The whole disc is the body (plain drag moves, R3/R5); Shift-drag rotates about the centre via
  the existing `shiftDragStart`/`shiftDrag` hooks, no jump at the press.
- The radius rides in the shared persisted `lengthPx`; a restored radius outside 0.5-500 km is
  replaced by the configured one.
- `tests/js/rose.test.mjs`; 206 Node tests in all.

## Eraser stage (2026-12-09)

Built in the main loop on `feature/rc3-eraser` from `eraser-spec.md` E1-E4.

- `drawing.js`: an `eraser` mode beside the pens (toolbar "Eraser", key `0`, configurable in
  `keys`). An eraser stroke is stored in the active layer with its own `widthPx` (from
  `tools-config.json` `eraser.width_km`, default 1 km, bounded 0.05-20 km on parse and restore)
  and drawn with `destination-out`. A layer holding eraser strokes is composed on its own
  offscreen canvas and then copied onto the overlay, so the eraser clears only that layer; a
  layer without one draws straight onto the overlay as before. Undo removes an eraser stroke
  like any other, bringing back what it erased.
- In eraser mode `isMarkerActive()` / `selectedMarkerColor()` report no pen, so tool bodies grab
  as in hand mode and the harppi pen does not draw; the eraser never snaps to a ruler edge.
- Checked in headless Chrome (a scratch page driving the real module): an eraser on the top
  layer cut only that layer's line, the line below showed through the gap.
- 213 Node tests.
- **E5** (user feedback): in eraser mode a narrow black dashed circle, the eraser's width
  across at the current zoom, follows the pointer over the chart (`pointermove` on the viewer
  element); it goes when the pointer leaves the chart or another mode is picked. Checked in
  headless Chrome: the circle matches the gap a rub leaves.
- **E6** (user feedback): with a pen selected, Shift held makes the eraser act (`effectiveMode()`
  in drawing.js; Shift read from keydown/keyup, from each pointer event, reset on window blur).
  The toolbar shows Eraser active and the dashed outline shows while Shift is held; a stroke
  keeps the kind it started as. `isMarkerActive()`/`selectedMarkerColor()` still follow the
  selected pen, so the harppi pen draws with Shift as H20 says. chart-tools.js's snap-band
  carve-out no longer applies with Shift, so Shift + press on a ruler body turns it. Checked in
  headless Chrome: a Shift press erased (on the active layer only), the toolbar showed Eraser
  while Shift was down and the pen again after it was released.

## Tool cursor (2026-12-09, light workflow)

`tool-cursor-spec.md` P1-P4, built in the main loop (user: *"this map tool work is very
iterative and experimental and light. use a lightweight workflow for this."*).

- `drawing.js` draws the pointer tool on its overlay after the layers: the harppi's pen shape
  (drawing colour body, wooden cone, coloured tip, dark cap) with its tip on the pointer, or a
  pink-and-blue rubber block with the dashed size circle for the eraser (also for Shift with a
  pen). Fixed screen size, leaning up-right. The system cursor is hidden while one shows.
- Hidden in hand mode, off the 32m tier, off the chart, and where a press would grab a tool:
  `chart-tools.js` exposes `pressWouldGrab(chartPoint, shiftKey)`, the same decision its press
  handler makes (`hitGrabs`, now shared), wired through `index.html`. A stroke in progress keeps
  its pen shown.
- Checked in headless Chrome: pen, Shift-eraser, over a tool (nothing, normal cursor), hand.
- **H25** (harppi, same branch): `handleDragStart` records whether Shift was held at a press on
  the pen (`penShiftScale`); if so the drag uses the pen arm's Shift solve and opens no stroke,
  for the whole drag. drawing.js marks a harppi-driven stroke (`externalStroke`) and draws no
  pointer tool while it is open, so Shift never shows an eraser there. Checked with a Node drag
  harness: pen without Shift draws (Shift later ignored); with Shift at the press, no stroke,
  spread changes, needle fixed.

## Toolbox, the box (2026-12-09, light workflow)

`toolbox-spec.md` T1-T3: new `static/toolbox.js` (pure size/position core + DOM wiring), a
`#toolbox` element outside `#chart-area` (fixed, brown, rounded, z above the overlays) placed
over the chart area: height 60% of it, width a third of that, initially at the right edge and
vertically centred, draggable and clamped inside the area, re-laid on window resize.
`tests/js/toolbox.test.mjs`. Checked with a headless-Chrome screenshot of the page.
- **T4**: the tool-button containers moved from `#toolbar` into `#toolbox` (same ids, so no JS
  change), stacked in a column, full-width buttons; `toolbox.js` starts a box drag only off the
  controls; `chart-tools.js` calls `setPointerCapture` on `#chart-area` when a tool gesture
  starts, so moves and the release keep arriving while the pointer is over the toolbox (which is
  outside `#chart-area`). Headless-Chrome screenshot checked.
- **T5**: `chart-tools.js` takes an optional `toolboxElement`; a move released inside its rect
  removes the instance (alongside U22's own-button drop). Checked in headless Chrome with the
  real chart-tools and ruler over the vendored viewer: a ruler moved on the map stays, released
  in the box is removed, released just beside the box stays.
- **T6**: `chart-tools.js` toggles a `dragging` class on the tools canvas for the length of a
  gesture (start, release, abandon); `#tools-overlay.dragging` has z-index 11, over the box's 10.
  Headless-Chrome screenshot mid-drag: the ruler shows over the box.
- **T7**: `chart-tools.js` `registerKind` puts a `pointerdown` on the kind's button that creates
  an instance at the pointer's chart point and starts a move gesture (grab offset 0) with the
  pointer captured to `#chart-area`; the release goes through the normal path (T5 put-away or
  save). A capture-phase click listener on the button swallows the click that would otherwise
  add a second instance. Checked in headless Chrome with the real ruler: spawn + drag lands at
  the release point, a press + release in the box leaves nothing, a later real click still adds.
- **T8**: `harppi.js` / `rose.js` controllers gain `drawPreview(canvas)`, drawing a non-managed
  instance with the instance's own `draw` at a fitted scale (`draw` takes an optional
  `scaleOverride`); two canvases at the bottom of `#toolbox`; `toolbox.js` calls `onLayout` when
  the box width changes; the page also redraws them on config load and pen change. Headless
  screenshots at 1200x700 and 1600x1000.
- **T9**: `clampToolboxPosition` takes a minimum visible fraction (horizontal only);
  `minVisibleFractionFromConfig` parses `toolbox.min_visible_fraction`; the toolbox controller's
  `setConfig` applies it on config load. Tests for both.
- **T10**: `chart-tools.js` `addSpawnSource(kind, element)` attaches T7's spawn-and-drag to any
  element; the page registers both pictures; `toolbox.js` leaves `.tool-preview` presses alone.
  Headless check: a press on a picture and a release on the map leaves one tool at the release
  point.
- **T11**: `ruler.js` controller `drawPreview(canvas)` (ruler `draw` takes `scaleOverride`); a
  `#ruler-preview` canvas above the harppi's, registered as a spawn source. Headless screenshot
  at 1600x1100.
- **U36**: `ruler.js` draws no end circles; the instance hit-tests with handle radius 0, which
  `hitTestRuler` now accepts as "no handles" (test added). The toolbox picture pads for the 0 and
  end numbers instead of the circles.
- **T12**: the page passes `toolbarContainer: null` to the ruler/harppi/rose controllers, which
  now append their button only when given a container; the three toolbar divs are gone. The
  button element still exists (detached) as the kind's U22 drop target, harmlessly empty.
- **T13**: `drawing.js` takes an optional `penContainer`: with it, each colour is a `canvas.pen-pick`
  there instead of a swatch button (`drawPenAt` now takes a context, size and direction, shared
  with the pointer pen); `setButtonStates` marks the active/disabled pen; `drawPenPickers()` is
  called on toolbox layout. Headless screenshot checked.
- **T14**: `drawing.js` takes an optional `modeContainer` for the Hand and Eraser buttons;
  `setButtonStates` covers it too. `#mode-buttons` sits after `#pen-picks` in the toolbox.
- **T15**: with a `modeContainer`, `drawing.js` makes the Hand/Eraser controls `canvas.mode-pick`
  and draws them in `drawPenPickers` (`drawEraserAt` now takes context/size/direction; new
  `drawHandAt`). Headless screenshot checked.
- **T16**: `pointerTool()` returns "hand" in hand mode; `drawPointerTool` draws `drawHandAt`
  (28 px, then 14 px on "make hand at cursor 50% smaller") at the hover point; `onHoverMove` now tracks the pointer in hand mode too. Headless
  check of the drawn hand and `cursor: none`.
- **T17**: the Undo button is no longer built; `undoLastStroke` stays for Ctrl/Cmd+Z.
- **T18**: `toolbox.js` `drawTrashBin(canvas)`; `#clear-tools-btn` is now a `canvas.trash-pick` after the rose picture, same click handler, redrawn with the other pictures. Headless screenshot checked.
- **U37**: `DEFAULT_RULER_SPEC` 30 km / 3 km; shipped config the same; `drawPreview` draws with a fixed `PREVIEW_RULER_SPEC` (the old 10 km look) by swapping the controller `spec` around the draw. Tests updated.
- **T19**: `WIDTH_PER_HEIGHT` 0.7 / 3; tests updated. Headless screenshot: everything fits at 1000 px tall.
- **T20**: `#toolbox` border 12px #a5764b, dark outline moved to a box-shadow ring. CSS only.
- **L1/L2** (`layer-bar-spec.md`): `#layers-toolbar` moved out of the toolbox to a fixed left bar;
  `#chart-area` left 30px; `.layer-row` restyled as a vertical tab (`writing-mode: vertical-rl`);
  "+ Layer" became "+". `renderLayers` unchanged apart from the label class/title. Headless
  screenshot checked.
- **L3**: core `deleteLayer(store, id)` (+2 tests); controller `deleteLayer` (refused mid-stroke); an inline-SVG bin button on each tab, red on hover.
- **L4**: core `activateTopVisible(store)` (last visible layer in array order; +1 test), called by the controller on load, add, delete and show/hide (show/hide refused mid-stroke). The page lists tabs last-first, a tab click toggles visibility, `.layer-row.off` is grey; checkbox removed. Headless check of state and look.
- **L5**: the Clear button is no longer built (`clearStrokes` stays in the core); the then-empty `#draw-toolbar` is hidden by `:empty`. Subproject CLAUDE.md layer line updated for L1-L5.
- **L6**: core `moveLayer(store, id, toIndex)` (+1 test); controller `moveLayer` re-derives the active layer, saves and redraws; the page drags a tab with pointer capture, marks the drop slot, maps it to an array index ((n-1) - slot) and swallows the click that ends a drag. Headless drag check: top tab to bottom gives the expected order and draw layer.
- **L7**: `#add-layer-btn` moved before `#layer-rows`. HTML order only.
- **L8**: `.layer-row.active` CSS: border instead of background. Headless screenshot checked.
- **L9**: pure `rollSecondsFromConfig` and `rollCoverage` (+3 tests); the controller keeps `rolls` per layer (a deleted layer keeps rolling off from its own object), clips each rolling layer to its coverage in `redraw`, draws the tube/tint edges after the layers, and drives frames with requestAnimationFrame only while a roll runs. Headless mid-roll screenshot (clock frozen) checked.
- **L10**: pure `filmOpacityFromConfig` (+1 test); `redraw` fills the (clipped) view with the film colour before each visible layer's lines; `setConfig` reads it and redraws. Headless screenshot checked.
- **L11**: core `renameLayer` (+1 test), controller `renameLayer`; page: click deferred by `LAYER_DBLCLICK_MS` (250), `dblclick` opens a fixed `#layer-rename` input (keydown not propagated, so pen keys do not fire). Headless check: click, click, dblclick, type, Enter leaves the layer renamed and still on.
- **L12**: per-tab bin and its CSS removed; `#layer-trash` above `#add-layer-btn`; the L6 drag marks it `armed`/`hot` by pointer y against the bin, and a drop over it calls `deleteLayer` instead of `moveLayer`. Headless drag check: dropping the bottom tab on the bin deleted that layer only.
- **L13**: CSS font stack on `.layer-name` and `#layer-rename`. Headless screenshot (Windows: Courier New).
- **L14**: `#toolbar` and its select/buttons added to the L13 font rule.
- **T21**: `layout()` sets the width, `height: auto` and `max-height` = area height, redraws the pictures (onLayout) and then measures the box to place/clamp it; a ResizeObserver re-runs layout when a later picture redraw changes the height. `drawTrashBin` scales from a 100 px design width. `#pen-picks` lost `margin-top: auto`. Headless screenshots at 1000 and 600 px tall.
- **T22**: `#toolbox` background: a sheen gradient, a dark-grain SVG (feTurbulence + feColorMatrix data URI) on the padding box and a light-grain one on the border box under a transparent 12 px border; inset shadows for the well. Headless screenshot checked.
- **T23**: the two grain SVGs regenerated: 4-octave grain with wider colour range, a low-frequency noise mapped to dark alpha blotches composited over it, and 14 seeded pale scratch lines. Headless screenshot checked.
- **T24**: new `static/wear.js` (`PetrobrainWear.fillPath` — a seeded, seamless 256 px scratch/stain tile as a pattern transformed into the tool frame; `font()`); ruler/rose/harppi `draw` restyled and call it between body fill and markings; harppi `fillMetalBar`/bow band via `wearMetal`. Headless screenshots of the tools at map size and in the box.
- **T25**: `drawing.js` `drawPenAt`/`drawEraserAt` restyled with `wearOn` (wear.js) and an ageing overlay; harppi pen likewise; `toolbox.js` `drawTrashBin` repainted with wear. Headless screenshots checked.
- **T26**: a `pointerdown` on each `.pen-pick` calls `setMode(color)` (click handler kept).
- **T27**: `pointerdown` on the eraser control calls `setMode(ERASER)`.
- **T28**: `initialToolboxPosition` top = area height - box height - margin; test updated.
- **L15**: `drawing.js` `FILM_RGB` (232,226,196) for the film and the roll tint; `drawFilmWear(layer)` fills the clipped view with the wear.js "plastic" pattern, anchored at a per-layer chart point and angle hashed from the layer id, tile 25 km, strength `filmOpacity` x 6. Headless screenshot checked.
- **L16**: `drawFilmWear` rewritten: levels of scratch length 2^L km (L -4..9), each a grid of cells of 3 lengths with one hashed scratch per (layer, level, cell); only levels near 90 screen px long are drawn, weighted by log distance; cell count capped per level; one linear projection per frame. No wear.js pattern on the film any more. Headless screenshots at three zooms.
- **L17**: `redraw` translates a moving layer by (coverage - 1) x view width and clips it to the view rect instead of clipping at the edge; the layer-canvas (eraser) path draws at the same shift; `drawSheetEdge` replaces `drawRollEdge`. Headless frozen-clock frame checked.
- **L18**: per sliding sheet: translate, then rotate about the view centre by -7 deg x (1-coverage)^2 with a drop of 6% x the same factor; the clip is nested so the edge is drawn in sheet coordinates; the eraser-layer canvas is now drawn in the context transform (CSS-px size) instead of an identity transform. Headless frames near the edge checked.
- **L19**: controller `addLayer` calls `startRoll(layer, "on")`.
- **U38**: chart-tools `viewWidthChartPx()` is passed to factories at take-out (`spawnAndDrag`, `addInstance`); `sizePx` persisted. ruler.js `scaledRulerSpec`/`niceStepKm`/`screenFractionFromConfig`, each instance wraps its methods so module `spec` is its own scaled spec (preview pinned with `fixedSpec`). harppi.js same, with the factory body itself run under the instance spec (`buildTool`). rose.js `radiusForViewPx`, numbers scale with radius. tests/js/tool-size.test.mjs. Headless render at 100 and 300 km views checked.
- **U39**: harppi.js `ARM_DRAW_WIDTH_ARM_FRACTION`/`GRIP_DRAW_LENGTH_ARM_FRACTION` for drawing only (hit-test widths untouched); tick fractions 1/20, 1/10; `bowBandExtent` outer 1.5 x label; default and config label 0.6 km; tests updated.
- **T29/U40**: drawing.js `pointerCanvas` option; `drawPointerTool` sizes/clears it and paints via `drawPointerAt` with `ctx` swapped; index.html `#pointer-overlay` (z 12). harppi `DEFAULT_SCREEN_FRACTION` 0.4, config 0.4. Headless stub check: hand painted on the pointer canvas over an element.
- **U41**: harppi.js tick fractions 0.3/20, 0.3/10; DEFAULT minor 2.5, label 1.0 (config too); labels collected per draw and drawn every n-th, n = 1, 2, 4, 8.. until no neighbouring pair overlaps (measureText). Headless render at 100/300 km views.
- **U42**: harppi.js `bowFrame(hinge, needle, marker)` (needle direction + which way the pen arm lies, from the actual points), `bowScaleAngleRad` (2 x apex half), `BOW_ZERO_PAD_FRACTION`; draw and `onBowBand` use them (onBowBand signature now takes needle/marker); minor-gap check doubled; tests for 0 at the needle, no band past it, pen arm on the reading.
- **R5**: rose.js draw: one path of 36 spokes from 1.4 x the centre-cross half-length to the inner ring (or R - major tick), `SPOKE_STROKE`. Headless render checked.
- **U43**: harppi.js `HARPPI_TEXTURES` (measured: dot centroids, alpha-mask tips/ends, arc centre from a circle fit to the band midline -- centre (-5.7, 204.3), inner ~502, outer ~620, rivets at 85.8 and -16.1 deg); `loadTextures`, `placeImage` (two-point fit), `drawTexturedHarppi`, `drawTexturedArc` (48 clipped wedges, linear angle map, mirror if reversed), `drawArcScale`; `bowBandExtent` from the picture, `arcEndPadsRad` for the grab band; preview bounds include the arc; index.html `onTexturesLoaded` redraws the box picture. Headless renders at 40/100 km and the box picture checked.
- **U44**: ruler.js `RULER_TEXTURE`/`rulerCapFractions`, texture load + `drawTexturedRuler` (3-piece drawImage, ticks, bold numbers, KM), hit length + 2 x longer cap, preview pad covers caps; harppi head constants; drawing.js `PEN_PICTURES`/`drawPenPicture` in `drawPenPickers`; index.html #toolbox border-image + onLayout sets border/border-image widths; rulerController `onTexturesLoaded`. Headless: page copy (box, pens, ruler, harppi pictures), map renders at 100/300 km.
- **U45**: drawing.js `drawPenAt` draws `penPictures[color]` when loaded (tip at `tip`, along `dir`, length L); pen-picture onload also `redraw()`s. Headless stub: blue pen picture at the pointer.
- **U46**: drawing.js `drawHandAt` now draws a four-way arrow (one closed 28-point outline, cream fill, dark stroke); `HAND_POINTER_PX` 20. Headless: pointer and toolbox pick.
- **U47**: chart-tools.js `onPointerDownCapture` accepts mouse button 2 on a tool (`forceShift` on the gesture; `shiftNow` in move); drawing.js `onRightDown/Move/Up` (capture phase on #viewer) feed onPress/onDrag/onRelease with `state.rightErase` making `effectiveMode` the eraser; index.html contextmenu selects the hand only when the right button moved <= 4 px. Headless stub: right-drag with the red pen stored an eraser stroke; the tool path checked by reading only.
- **U48**: index.html: the contextmenu listener only suppresses the menu; a middle-button click (pointerdown/up on #chart-area, <= 4 px) calls selectHand, mousedown button 1 preventDefault (no autoscroll). Headless stub: a right-click with no move stored a one-point eraser stroke.
- **U50**: new `static/grid.js` (pure core: `gridLabel`, `toLocal`, `hitTestGrid`, `shiftRotateStart/shiftRotate`; controller registers kind `grid`, preview picture), wired in index.html below the rose (`grid-preview`, spawn source, tier gating, previews redraw). `tests/js/grid.test.mjs` (7 tests). Headless: grid at a ~350 km view, turned and unturned; toolbox page render with the picture under the rose.
- **U51**: grid.js `gridCorners`; `shiftRotateStart` picks the corner farthest from the press as pivot, `shiftRotate` turns centre and angle about it. Test: pivot corner unchanged after a 30 deg swing.
- **U52**: grid.js `LABEL_SIZE_KM` 2.5 (chart-fixed), labels on N/S/E/W; `hitTestGrid` edges only. Tests updated (inner line free, edges grab, turned too). Headless at two zooms.
- **U53**: grid.js `FRAME_KM` 5, frame fill/wear/rim from rose T24, labels centred in the frame bands with `PetrobrainWear.font`; `hitTestGrid` grabs the frame band (+ grab margin), never the square interior. Tests updated. Headless map render + toolbox.
- **U60**:
  - chart-tools.js: pure `twoFingerRigid` (the turn from the inter-finger direction; the tool keeps
    its offset from the finger midpoint); a gesture `"two"` mode (`startTwoFinger`,
    `twoFingerMove`, `twoFingerLift`); `lastPoint` kept on move/handle gestures; a kind's optional
    `twoFingerStart`/`twoFingerDrag`.
  - harppi.js: pure `solveTwoSpotDrag` (the spread from the gap between the two arm spots, then the
    pose that puts them under the fingers) and `armOfZone`; instance `twoFingerStart`/`twoFingerDrag`.
    The old "H3 not implemented" note is replaced.
  - Tests: 4 for chart-tools, 4 for harppi. Both solvers were broken on purpose and the tests went
    red.
  - Headless Chrome, synthetic touch PointerEvents on a scratch copy of the page:
    - a ruler turned 60.00 deg with both fingers still on its body;
    - harppi spread 41.9 -> 56.7 km, with each finger still on its own arm;
    - a second finger off the tool left the ruler unmoved.
- **U61**:
  - harppi.js: the head hit zone becomes `{zone: "body", part: "pivot"}`, so chart-tools moves it,
    and `shiftDragStart` refuses it.
  - Pure `scaleDragStart`/`scaleDragSpread`: the pointer's turn about the hinge in the press-time
    frame, added to the engraved angle, then inverted as spread = 2·arm·sin(angle/2) and clamped.
    `shiftDragStart` on the band returns the scale state.
  - New instance method `touchDragIsShift(zone)` (the band). chart-tools.js forces Shift for a
    non-mouse press on such a zone.
  - Tests: 3 for the scale drag (the broken sign was caught); the head hit tests updated.
  - Headless Chrome, all as specified:
    - head drag with touch, mouse and right-drag: moved 671 px, 0 deg turn, spread unchanged;
    - band drag with touch and right-drag: spread 41.9 -> 35.5 km, no move or turn;
    - band left-drag: moved, spread unchanged.
