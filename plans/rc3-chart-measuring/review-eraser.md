### Review Summary

Light review of `feature/rc3-eraser` (tip `3d3fba3e`, base `main` `10ccd5a7`) per
`plans/rc3-chart-measuring/eraser-spec.md` E1-E6 and the user's approval after live-testing.
Scope: correctness bugs and invariant breaks only, no nits, per the user's instruction.

Read the full diff (`drawing.js`, `chart-tools.js`, `tools-config.json`,
`raster-chart-viewer/CLAUDE.md`, `drawing.test.mjs`, `eraser-spec.md`, `implementation.md`).
Traced each of the four named risk areas by hand:

- **dpr/transform in the compositing path** — `layerCanvas`/`layerCtx` are sized to
  `canvas.width/height` (already device px) and given the same `setTransform(dpr,0,0,dpr,0,0)`
  as the main `ctx`'s `scale(dpr,dpr)`, so strokes and the `destination-out` erase land in the
  same coordinate space. The `drawImage(layerCanvas, 0, 0)` that copies the composed layer onto
  the overlay is done under a reset-to-identity transform (`ctx.setTransform(1,0,0,1,0,0)`
  inside its own `save()`/`restore()`), which is required — without the reset it would be
  scaled by `dpr` a second time. Correct.
- **Shift state getting stuck** — `shiftHeld` is corrected from four independent live reads
  (`keydown`/`keyup` on `window`, the press's own `e.originalEvent.shiftKey`, every
  `pointermove`'s `e.shiftKey`) plus a `window` `blur` handler that forces it false, covering
  the "released while the page had no focus" case `onKeyUp` alone would miss. No path sets it
  true without a corresponding way back to false. A stroke captures `effectiveMode()` once at
  press time (`onPress`/`beginStroke`) and `onDrag` never re-reads mode, so a stroke keeps the
  kind it started as, as E6 requires.
- **External (harppi) stroke can never become an eraser stroke** — `beginExternalStroke` and
  `extendExternalStroke`/`endExternalStroke` are the only entry points harppi.js uses, and
  `beginExternalStroke` guards with `isAllowedColor(state.mode)` (ERASER is not in
  `ALLOWED_COLORS`), always passing raw `state.mode` — never `effectiveMode()`, so a
  Shift-prompted eraser can never leak into a harppi-driven stroke. `isMarkerActive()` /
  `selectedMarkerColor()` are likewise keyed off `isAllowedColor(state.mode)`, not
  `effectiveMode()` — deliberate per the spec ("harppi pen still draws with Shift (H20: no
  shift behaviour change)") and confirmed in `implementation.md`'s own log of the decision.
  Verified correct, not an oversight.
- **Sane values on stored widths** — `isSaneEraserWidth` requires `isFiniteNumber` (rejects
  NaN/Infinity, matching this project's `isFinitePoint` convention) and the configured
  0.05-20 km bound (`ERASER_WIDTH_MIN_PX`/`MAX_PX`). Enforced at all three entry points: live
  config parse (`eraserWidthFromConfig`), stroke creation (`beginStroke`), and
  deserialization (`parseStore` — a restored stroke with a bad `widthPx` is dropped, exercised
  by the "an eraser with a bad width is dropped" test).

Also checked: the `chart-tools.js` snap-band carve-out change (`!e.shiftKey`) correctly makes
Shift-on-a-ruler-body turn the ruler instead of drawing, independent of `isMarkerActive()`,
matching E6's stated exception. `tools-config.json` and `raster-chart-viewer/CLAUDE.md` were
updated in the same commits as described.

Ran:
- `node --check` on `drawing.js` and `chart-tools.js` — both clean.
- `node --test raster-chart-viewer/tests/js/*.test.mjs` — 213/213 pass, matching
  `implementation.md`'s own count. New eraser tests cover the pure-core logic (layer isolation,
  width validation, round-trip through storage, key config); the DOM-wired bits (`effectiveMode`,
  Shift tracking, canvas compositing, the dashed outline) are, per this subproject's own stated
  convention (`raster-chart-viewer/CLAUDE.md`'s "manual-only" exception list, now naming the
  eraser), checked manually in headless Chrome and recorded in `implementation.md` — not gaps
  against this project's own testing norm for these wiring layers.

### Required Fixes

None found.

### Optional Refinements

- A cosmetic inconsistency, not a data/state bug: while dragging the harppi's own pen-arm with
  Shift held and a pen selected, `onHoverMove` still computes `effectiveMode() === ERASER` (since
  it only reads `state.mode`/`shiftHeld`, not what is actually being dragged) and shows the
  dashed eraser outline, even though the harppi's drag draws normally in the selected colour in
  that case (by design, per H20/E6). The outline would read as "about to erase" when it will not.
  Low-value to chase given the user has already live-tested and approved E6's behaviour; worth a
  one-line note if it comes up again. (optional)
- `CHART_PX_PER_KM = 1000 / 32` is a fourth independent copy of the same constant already defined
  in `ruler.js`, `rose.js`, and `harppi.js`. Pre-existing pattern in this subproject (each tool
  module keeps its own copy rather than sharing one), not a new duplication introduced by this
  branch, and not scope for this review. (optional)

### Verdict
APPROVED

### Review Confidence
Full read of the diff and both spec/implementation-log entries; mutated nothing (light review,
all four flagged risk areas traced by hand against the code and confirmed with the existing test
suite, which passes in full). No live DCS/browser session available to this agent — the user has
already live-tested and approved E1-E6, which this review treats as the acceptance step, not
something to repeat here.
