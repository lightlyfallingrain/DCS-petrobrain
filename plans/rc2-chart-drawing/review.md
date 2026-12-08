# RC-2 — Review

Video game add-on context: this reviews a browser drawing layer over DCS World's own RasterCharts
in the raster chart viewer. Nothing here touches real hardware.

Branch `feature/rc2-chart-drawing`, reviewed at `5323437656db5d16c5b4419c4b686ce3fe9cb82d`
(fast-forwarded into this worktree from `56e23d56`, clean, no conflicts). Diff reviewed:
`ca2de19b..53234376` (10 files, `static/drawing.js` new, `static/index.html` +39/-0,
`tests/js/drawing.test.mjs` new, `CLAUDE.md`/`ROADMAP/RC-2.md`/plan docs/agent-memory).

### Review Summary

U1–U5 are all built, hand-checked against `plan.md`'s decisions (the ledger script found no
`**Answered` block in the format it expects — this plan answers the questions inline from the
2026-12-08 Explore conversation rather than using the "Decisions Requiring User Input" header, so
nothing was ledgerable mechanically; I read the five decisions by hand against the code instead):

- **U1 (32m tier only)** — `onTierOpened` sets `state.enabled = tier === "32m"`; toolbar buttons
  disabled and no strokes drawn otherwise (`drawing.js:481-493`, `:317-326`). Built.
- **U2 (draw mode / Space pan / two-finger pan-zoom / wheel zoom)** — built, and I did not take the
  implementer's claims about OpenSeadragon's internals on trust. I grepped the vendored
  `static/openseadragon/openseadragon.min.js` (4.1.1) directly and confirmed all three load-bearing
  claims:
  - `canvas-press`/`canvas-release` are raised with no `preventDefaultAction` field at all; only
    `canvas-drag` (among press/drag/release) carries it — so `onDrag`'s
    `e.preventDefaultAction = true` (`drawing.js:384`) is the only cancellable hook, and it is used
    correctly.
  - The `MouseTracker` dispatch is `else if(1===s.contacts){ ...; n.dragHandler(...) }else
    if(2===s.contacts){ ... moveHandler only, no dragHandler ... }` — a two-finger touch is
    structurally routed away from `canvas-drag` before `drawing.js` ever sees it, so no manual
    pointer-count bookkeeping was needed, and none was added.
  - `gestureSettingsByDeviceType("mouse")` returns `this.gestureSettingsMouse` itself (not a copy),
    so `viewer.gestureSettingsMouse.clickToZoom = false` on entering draw mode and restoring the
    captured original on leaving (`drawing.js:207`, `:330`) is a real, live mutation — this is the
    fix for a tap both drawing a dot and zooming in.
  - Mouse wheel zoom is untouched (no `canvas-scroll` handler added) — still works per U2.
  - Space handling is `drawing.js`'s own `window` keydown/keyup pair, not an OSD mechanism;
    confirmed OSD's `canvas-key` switch only covers arrows/+/-/Home, so there is no conflict.
    `isTypingTarget` (`drawing.js:334-340`) correctly exempts `INPUT`/`SELECT`/`TEXTAREA`/
    `contentEditable`, so Space still works in the terrain `<select>` and would in any future text
    input.
- **U3 (fixed chart-pixel width, 1px floor)** — `MARKER_WIDTH_CHART_PX = 16`, `MIN_SCREEN_WIDTH_PX
  = 1`, `screenLineWidth` floors on a non-finite/non-positive scale or result (`drawing.js:107-116`,
  tested). Built, one named constant as the plan asked.
- **U4 (sessionStorage per terrain, defensive read)** — `storageKey` includes `terrainKey`;
  `loadStrokes`/`parseStrokes` never throw on absent/malformed/wrong-shape/foreign-colour/non-finite
  data (`drawing.js:126-156`, 9 tests). Stroke format is plain JSON arrays of `{color, points}`, so
  the stated later move to Mission Interpreter briefings is unobstructed. Built.
- **U5 (undo + clear, no eraser)** — both wired to `undoStroke`/`clearStrokes` plus
  `saveStrokes`/`redraw` (`drawing.js:432-462`). Built.

**Coordinate transform.** Strokes are stored in OpenSeadragon "image coordinates", which are
defined against the tile source's *declared* `width`/`height` — confirmed from the vendored source
(`_contentSizeNoRotate`/`_contentBounds` derive from the source's own dimensions, and
`viewportToImageCoordinates`/`imageToViewportCoordinates` go through that). `buildTileSource` in
`index.html` (pre-existing from RC-1, unchanged by this diff) declares that size as
`2^maxLevel * tile_size_px` — the padded power-of-two square the plan assumes — with the real
chart's pixels starting at (0,0) inside it. So "image pixel" and "chart pixel" are the same unit at
full resolution, and `MARKER_WIDTH_CHART_PX` is correctly chart-anchored. `computeScale()` measuring
the on-screen distance between two chart points one pixel apart (rather than reading a zoom level)
is correctly rotation/flip-robust, as the plan flagged it should be.

**Resize/DPR.** `resizeCanvas()` re-reads `devicePixelRatio` and the viewer element's bounding rect
on every `redraw()` (itself hooked to `update-viewport`/`animation`/`resize`), so a DPR or size
change is picked up on the next frame. `ctx.scale(dpr, dpr)` plus CSS-px-unit screen math is
internally consistent.

**Listener lifecycle.** `PetrobrainDrawing.createController` is constructed exactly once at page
load, right after the single `OpenSeadragon(...)` call; `viewer.addHandler`/`window.addEventListener`
calls happen once inside it. `openTier` calls `viewer.open()` (which OpenSeadragon's own code reuses
the same `Viewer` instance for) and `drawingController.onTierOpened(...)` on every terrain/tier
switch — it does not reconstruct the controller or re-register handlers. No leak across switches.

**Sane values.** Every point from a pointer event or from `sessionStorage` is checked with
`isFinitePoint`/`isFiniteNumber` before it can reach the stroke list, the canvas, or storage
(`drawing.js:35-48`, used at `beginStroke`, `appendPoint`, `parseStrokes`, `onPress`). This is the
JS-side equivalent of the project's `math.isfinite()` standing rule, applied consistently at every
point where data crosses from the DOM or from storage into the pure core.

**The implementer's own open design choice** — a tap with no drag places a dot rather than nothing
— is noted, not a blocker, per the plan leaving it open and the task's own instruction.

**Scope.** No Python/server files touched; `raster-chart-viewer/CLAUDE.md`'s new lines (Commands,
Testing, Structure) match what was actually built and the `node --test` glob-form fix the
implementer found. Checks run and passing: `ruff format --check`/`ruff check`/`mypy src`/`pytest`
(55 passed, unchanged code) via the main checkout's venv per the task's instructions; `node --check`
on `drawing.js` and on the page's extracted inline script; `node --test tests/js/*.test.mjs`
(23/23). The three new agent-memory files are correctly placed at the tree root
(`.claude/agent-memory/implementer/...`), not nested under the subproject, and the OpenSeadragon
reference memory's claims all independently verified true against the vendored source rather than
taken on trust.

### Required Fixes

- **`tests/js/drawing.test.mjs`'s own header comment is wrong and will mislead the next reader.**
  Line 4 says `Run with: node --test raster-chart-viewer/tests/js/`, but the implementer's own
  finding (recorded in `.claude/agent-memory/implementer/reference_node_test_directory_arg_fails_use_glob.md`
  and correctly reflected in `raster-chart-viewer/CLAUDE.md`'s Commands section) is that this exact
  directory-argument form raises `Cannot find module` on this Node version and the glob form
  (`node --test raster-chart-viewer/tests/js/*.test.mjs`) is required. The test file is the one
  place this got left stale — a one-line fix, but it directly contradicts a fact the same commit
  documented correctly two files away.

### Optional Refinements

- `drawing.js`'s `onDrag` leaves `state.activeStroke` set if Space is pressed mid-drag (pan takes
  over without cancelling the in-progress stroke); releasing Space and continuing to drag without
  lifting the pointer would resume appending to the same stroke. Because points are stored in chart
  pixels (pan-invariant), this produces no visibly wrong geometry — just an unusual edge case, not
  exercised by a test. Not a correctness defect; worth a note if it ever surprises in flight.
- The tap-places-a-dot behaviour (implementer's own resolution of the plan's one open question) is
  cheap to flip if the user wants a plain tap to do nothing instead, per the implementer's own
  framing.

### Verdict

APPROVED WITH MINOR FIXES — the one required fix is a one-line comment correction in the test file
with no code or behaviour change; everything else, including every U1–U5 behaviour and the
OpenSeadragon internals the implementer's design rests on, checked out against the vendored source
and the live test/lint/type runs.

### Review Confidence

Full read — `drawing.js` (504 lines) and the `index.html` diff read in full; every OpenSeadragon
API claim (`preventDefaultAction` gating, single-pointer `canvas-drag` gating, live
`gestureSettingsMouse`, `Point`-instance requirement, `viewerElementToImageCoordinates`'s basis in
the tile source's declared dimensions) independently re-derived from
`static/openseadragon/openseadragon.min.js` by grep, not taken from `implementation.md`'s account.
All four check suites (ruff format/check, mypy, pytest, `node --check`, `node --test`) run directly,
not assumed from the implementer's report.

#needs-flight carried on `raster-chart-viewer/ROADMAP/RC-2.md` once this merges: the user's own
acceptance step is in a browser, desktop and tablet, per `plan.md`'s "Acceptance" — draw in each
colour, pan with Space and two fingers, undo, clear, reload, switch terrain and back, switch to
64m and confirm the tools disable. Branch to fly: `main`, once merged.
