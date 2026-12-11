### Implementation Summary

RC-2 Stage 1 (freehand marker drawing on the 32m tier) built exactly as planned: one new
`static/drawing.js`, `static/index.html` wired to it, one new `tests/js/drawing.test.mjs`. No
change to the Python server or tile code.

### What the vendored OpenSeadragon 4.1.1 source actually does (checked against
`static/openseadragon/openseadragon.min.js`, confirmed with the npm `openseadragon@4.1.1` API
being the same version)

- **`canvas-press` and `canvas-release` do not carry `preventDefaultAction`** -- only
  `canvas-drag` (and `canvas-click`/`canvas-double-click`/`canvas-key`/the pinch handlers) do.
  Press alone never pans, so nothing needs cancelling there; `onDrag` is the only handler that
  sets `e.preventDefaultAction = true`, and only while a stroke is in progress and Space is not
  held.
- **OpenSeadragon's own `MouseTracker` already gates `dragHandler` to a single active pointer**:
  the call site is `else if(1===s.contacts){ ... n.dragHandler(...) }`, with a sibling
  `pinchHandler` branch gated on `"touch"===r.type` with two `pinchGPoints`. A two-finger touch
  therefore never reaches `canvas-drag` at all -- it is routed to `canvas-pinch` instead, which
  `drawing.js` never touches. This answers the plan's open question directly: no manual
  pointer-count bookkeeping was needed to keep two-finger pan/zoom from drawing.
- **`viewer.gestureSettingsMouse` is a live, directly-mutable object** (`gestureSettingsByDeviceType`
  returns the stored object, not a copy), so `viewer.gestureSettingsMouse.clickToZoom = false` on
  entering draw mode, restored to whatever it was on leaving, is exactly the plan's U2 fix for a
  click placing a dot and zooming in at once.
- **`viewport.viewerElementToImageCoordinates` / `imageToViewerElementCoordinates`** take/return
  `OpenSeadragon.Point` instances (not plain `{x,y}` objects -- `pointFromPixel` calls `.minus`/
  `.rotate` on its argument). `e.position` on press/drag/release events is already a `Point`
  instance internally, so it can be passed straight through; points built by `drawing.js` itself
  (e.g. the two sample points used to measure screen scale) are wrapped in
  `new OpenSeadragon.Point(x, y)`.
- Screen scale (screen px per chart px) is measured as the on-screen distance between
  `imageToViewerElementCoordinates(0,0)` and `imageToViewerElementCoordinates(1,0)`, rather than
  reading a zoom level directly -- robust to rotation/flip, which the plan left unspecified but
  this is cheap insurance against.
- Space-held panning and the typing-target guard are drawing.js's own `keydown`/`keyup` listeners,
  not an OpenSeadragon mechanism -- OSD's own `canvas-key` handling only covers arrow keys/+/-/Home
  and does not touch Space, so there is no conflict to resolve.

### Files Changed
- `raster-chart-viewer/static/drawing.js` (new) -- pure core (stroke list, undo/clear, point
  thinning, screen-width maths, JSON serialize/parse, all behind a `module.exports`/`window`
  dual export) plus a DOM/OpenSeadragon wiring layer (`createController`), guarded behind a
  `typeof document !== "undefined"` check so the file loads cleanly under `node --test`.
- `raster-chart-viewer/static/index.html` -- added the `#draw-overlay` canvas and `#draw-toolbar`
  container plus their CSS, a `<script src="drawing.js">` tag, `drawingController` construction
  right after the `OpenSeadragon(...)` call, and one call to `drawingController.onTierOpened(...)`
  inside `openTier`'s existing `.then()` callback.
- `raster-chart-viewer/CLAUDE.md` -- one line in Commands on the `node --test` invocation (see
  deviation below), one line in Testing noting `drawing.js`'s pure-core suite, one line in
  Structure listing `drawing.js` and `tests/js/`.

### Tests Added
`raster-chart-viewer/tests/js/drawing.test.mjs`, 23 cases against the pure core only (no DOM):
stroke creation/colour allow-list/non-finite-point rejection, point-thinning (kept vs. thinned vs.
no-prior-point vs. null-stroke no-op), undo/clear, `screenLineWidth` (normal, floored, and the
NaN/Infinity/zero/negative-scale fallback -- the "sane values" requirement), and
`serializeStrokes`/`parseStrokes` round-tripping plus defensive parsing (malformed JSON, null,
non-array, disallowed colour, non-finite points dropped from an otherwise-valid stroke, a stroke
left empty after filtering is dropped entirely).

### Checks
raster-chart-viewer/ (only subproject touched):
- `ruff format --check src tests`: pass
- `ruff check src tests`: pass
- `mypy src`: pass (`Success: no issues found in 9 source files`)
- `pytest tests -q`: pass, 55 passed (unchanged code -- no Python was touched by this feature)
- `node --check static/drawing.js`: pass
- `node --check` on the inline script extracted from `index.html`: pass
- `node --test tests/js/*.test.mjs`: pass, 23/23

### Notable Discoveries
- **The main checkout's `raster-chart-viewer/.venv` had only `pillow` and `pip` installed** --
  `ruff`/`mypy`/`pytest` were missing entirely (`pip list` showed just those two), so none of the
  Python checks could run until I installed the exact pinned versions `CLAUDE.md`'s own "reinstall
  with" command documents (`ruff==0.16.6 mypy==2.3.1 pytest==9.1.1`, alongside the already-present
  `pillow`). This is restoring the subproject's already-declared/documented dependencies, not
  adding a new one; flagging it since it means the venv was incomplete before this task and any
  other subproject whose checks silently "pass" by not running is worth a glance.
- **`node --test <directory>/` does not discover `.mjs` test files on this Node (v22.14.0) in this
  environment** -- it raises `Cannot find module '<directory>'` instead of walking it, both with
  and without a trailing slash. `node --test <directory>/*.test.mjs` (shell-glob-expanded to
  explicit file arguments) works and is what the Commands section now documents, and what the
  task's own bash example effectively becomes once the shell expands it. Not a drawing.js defect;
  recorded so the next person doesn't lose time on it.
- No deviation from the plan's shape (U1-U5, the mermaid flow, the four wiring points). The one
  design choice the plan left open -- whether a plain tap with no drag should place a dot -- was
  resolved as yes: `beginStroke` always records the press point immediately, so a one-point
  stroke exists already on release even with zero drag, and is rendered as a filled circle of the
  same marker width. It is undoable like any other stroke. This seemed the more useful behaviour
  for a "mark a spot" gesture and is cheap to change if the user disagrees on first flight.
