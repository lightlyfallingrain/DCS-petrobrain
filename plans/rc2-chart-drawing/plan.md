# RC-2 — Freehand marker drawing on the 32m chart: plan

Video game add-on context: the raster chart viewer shows DCS World's own RasterCharts. This is a
browser drawing layer over a game map.

Branch: `feature/rc2-chart-drawing`. Roadmap entry: `raster-chart-viewer/ROADMAP/RC-2.md`.
The page only changes: `static/index.html`, plus one new `static/drawing.js`. The server, cache and
tile code are untouched.

**Alignment roles skipped:** no Petrovich behaviour depends on this, which is the same reasoning as
RC-1. The user's decisions below are the behaviour spec.

## User decisions (2026-12-08)

- **U1 — 32m tier only.** "32km map" means the 32m tier. On any other tier the drawing controls
  are disabled and no strokes are shown.
- **U2 — Draw mode.** Picking a marker (red, blue or black) enters draw mode. A "hand" button
  leaves it. In draw mode, a one-pointer drag draws. **Holding Space pans** (the usual desktop
  convention), and on a touch screen **two fingers pan and zoom**. The mouse wheel still zooms.
  User: *"Press and hold space to pan, this is typical solution. On touch screen two fingers
  pan/zoom."*
- **U3 — A fixed-width marker.** Width is fixed in chart pixels, so a line looks thicker zoomed in
  and thinner zoomed out, like a real marker on paper. The width is still to be chosen (*"width
  TBD"*). The first cut is `MARKER_WIDTH_CHART_PX = 16`: about 0.5 km if the tier is 32 m/px,
  which is about 1 mm on a 1:500k paper chart. It is one named constant, to be tuned by eye.
  A floor of `MIN_SCREEN_WIDTH_PX = 1` keeps a stroke visible when zoomed far out. Without the
  floor it would draw below one screen pixel and vanish.
- **U4 — Session storage only.** Strokes are kept in `sessionStorage`, keyed by terrain. They
  survive a reload or a terrain switch in the same tab. Closing the tab drops them. Nothing is
  stored on the server. **Later:** the drawings will be coupled with Mission Interpreter mission
  briefings and saved there (user). That is not built now; the stroke format is kept plain JSON so
  it can move.
- **U5 — Undo and clear.** "Undo" removes the last stroke and "Clear" removes all of them. No
  eraser.

## Shape

```mermaid
flowchart LR
  P[pointer events on viewer] -->|draw mode, 1 pointer, no Space| D[drawing.js: stroke in chart px]
  P -->|Space held / 2 touches / hand mode| O[OpenSeadragon pan + zoom]
  D --> S[(sessionStorage per terrain)]
  O -->|viewport change| R[redraw canvas overlay]
  D --> R
```

1. **The overlay** is a `<canvas>` absolutely positioned over `#viewer` with
   `pointer-events: none`. It is resized to the viewer's size × `devicePixelRatio`, and redrawn
   from the stroke list on every OpenSeadragon `update-viewport`, `animation` and `resize` event.
2. **Stroke coordinates are chart (image) pixels** of the open 32m tier. The tile source's origin
   is chart pixel (0, 0) at base level, so
   `viewer.viewport.viewerElementToImageCoordinates` and `imageToViewerElementCoordinates` are the
   whole transform. Screen width = `max(MIN, MARKER_WIDTH_CHART_PX × screen px per image px)`.
3. **Input** goes through OpenSeadragon's own `canvas-press`, `canvas-drag` and `canvas-release`
   viewer events, not a second event layer. In draw mode, when Space is not held, the handler
   records points and sets `preventDefaultAction` so OpenSeadragon does not pan. Two-finger
   pinch-pan comes from OpenSeadragon's own pinch gesture and is left alone. A drag that is part
   of a multi-touch gesture does not draw. Exactly how OpenSeadragon 4.1.1 reports the pointer
   count to the drag handler is checked against the vendored source at implementation. Click to
   zoom is turned off in draw mode, because otherwise a click places a dot *and* zooms in.
4. **`drawing.js`** holds two layers. The pure core has no DOM: a stroke list with undo/clear,
   point thinning (skip a point closer than ~2 screen px to the last), screen-width maths, and
   to/from JSON. The wiring to the viewer, canvas and toolbar sits on top. The core is unit-tested
   with Node's built-in `node --test` (Node is already used for `node --check`; no package, no
   new dependency).
5. **Toolbar:** a group after the tier buttons: three colour swatches, a hand button, Undo and
   Clear. The active tool is highlighted. The group is disabled when the tier is not 32m. Colours
   are a marker red, blue and black, tuned to read on a TPC-style chart. Plain styling for now;
   the polish is [[RC-B3]].

## Stages

One stage. It is small, and every piece is needed for the first visible result.

- `static/drawing.js`, `static/index.html` changes, and `tests/js/drawing.test.mjs` for the core.
- Checks: the subproject's ruff/mypy/pytest (unchanged code, still run), `node --check`, and
  `node --test`.
- Acceptance: the user, in a browser, desktop and tablet. Draw in each colour, pan with Space and
  two fingers, then undo, clear, reload, switch terrain and back, and switch to 64m (controls
  disabled). Carried as `#needs-flight` on RC-2 once merged.

## Out of scope

Measuring ([[RC-3]]); 64m ([[RC-B2]]); look and handling ([[RC-B3]]); saving with mission
briefings (later, Mission Interpreter); an eraser.
