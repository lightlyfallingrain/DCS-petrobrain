# raster-chart-viewer/CLAUDE.md

Subproject instructions for the raster chart viewer. Augments the root `CLAUDE.md` -- read that
first for overall Petrobrain architecture; this file adds stack/testing/structure specifics that
apply only within `raster-chart-viewer/`.

Roadmap: `raster-chart-viewer/ROADMAP/` (index `raster-chart-viewer-roadmap.md`, ID prefix `RC-`;
`ROADMAP.md` here is the usual pointer). The first milestone, [[RC-1]], was the mission-interpreter
backlog item MI-B4 until 2026-11-16, when the user made this a subproject in its own right
(*"Let's treat it as a proper sub module of Petrobrain."*). See also
`plans/raster-chart-viewer/plan.md` for the plan this subproject was built from. See `README.md`
for run instructions, including the Stage 7 Windows live check.

## What this is

A standalone LAN service, independent of every other Petrobrain subproject, that serves an
installed DCS World terrain's `RasterCharts` as a standard pan/zoom tiled map in a browser. **No
Petrovich behaviour depends on this** -- it is a crew reference tool (the paper chart on a tablet),
not a perception/belief/decision feature. **The runtime (`server.py`, `sheets.py`, `chartfit.py`,
`__main__.py`) imports nothing from any other subproject**, and nothing else in the repo depends on
its output. The one exception is the offline fit-building tool, `tools/fit_chart.py` (plan Stage 2,
[[RC-4]]), which imports `dcs_coords` (and, in its own `fit` dependency group, `pyproj`/`numpy`) to
decode tiles and convert control points -- a one-off desk-run script, run in WSL next to the
Windows server, not something the running server ever loads. See "Chart fit (RC-4)" below.

HQ chart layers (plan Stage 3/4, [[RC-4]]): the (future) Mission Interpreter can lay a transparent
sheet -- route lines, circles, text -- onto the open terrain's 32 m chart via a small REST API
(`sheets.py`/`server.py`), which the page (`hq-sheets.js`) polls and renders as an ordinary,
bottom-of-the-stack drawing layer. `tools/send_test_sheet.py` stands in for the Mission Interpreter
until it exists. See "API" below.

Tiles are made on demand from the installed DCS terrain's zip(s) -- no bulk extraction, and nothing
here ever writes into the DCS install. See `research/2026-11-16-rastercharts-all-terrains-recon.md`
for the file-layout/naming/sheet-mosaic facts this service is built against.

## Chart fit (RC-4, Stage 2)

A terrain/tier's chart<->DCS x/z fit is **one per 1 degree lat/lon cell** ("paper sheets" are seam
bookkeeping only, U20), built offline from the printed graticule and a handful of the user's own
clicks. **The accepted fits are committed, in `raster-chart-viewer/fits/`**, the server's default
`--fits-dir` (U12 reversed, user, 2026-12-15: *"Add the fits to git. These are important data and not likely to change."* -- a fit is numbers measured off ED's chart
pictures, no imagery). A `PUT .../fits/...` writes there, so a new fit shows up as a git diff to
commit. The calibration clicks and results stay machine-local in `<state-dir>/`. The procedure, in order, all from `raster-chart-viewer/` with `fit_chart.py`'s own
`fit` dependency group installed and `dcs_coords` on `PYTHONPATH`:

```sh
# 1. Survey the chart and push the sheet/cell map for the user to look at (desk, repeatable).
python tools/fit_chart.py calibrate --watch --dcs-install "F:\Games\DCS World" \
    --terrain Syria --tier 32m --state-dir state --server http://<viewer-host>:7801

# 2. Once every cell is "good" or "no_data": assemble the runtime fit candidate from the
#    server's current per-cell results. Numbers-only; never itself clears the gate (below).
python tools/fit_chart.py build-fit --terrain Syria --tier 32m \
    --server http://<viewer-host>:7801 --dcs-version <version> --fit-id <id> --out candidate.json

# 3. Push a 3km search ring for every gate-candidate navaid (read live from beacons.lua),
#    then the user taps each printed symbol in the viewer.
python tools/fit_chart.py navaid-gate --push --dcs-install "F:\Games\DCS World" \
    --terrain Syria --tier 32m --fit candidate.json --server http://<viewer-host>:7801

# 4. Score the taps against the gate bar (U21) and, on a pass, PUT the fit live.
python tools/fit_chart.py navaid-gate --report --dcs-install "F:\Games\DCS World" \
    --terrain Syria --tier 32m --fit candidate.json --server http://<viewer-host>:7801 \
    --report-out gate-report.json --svg-out gate-report.svg

# 5. Desk check: lay every graticule crossing and gate navaid the fit covers on the chart.
python tools/fit_chart.py fit-points --fit candidate.json --dcs-install "F:\Games\DCS World" \
    --out fit-points.json
python tools/send_test_sheet.py --fit-check --points fit-points.json --terrain Syria
```

**U21's gate bar** (replacing U6's original 100 m/200 m, after the first live run showed the
accuracy claim actually rests on the per-cell graticule fit, not a navaid symbol's print
position against DCS): median at most **1000 m**, every tap at most **2000 m**, over at least 12
navaids on at least 4 cells/sheets; a sheet whose own navaids all miss the same way (mean vector at
least 500 m and at least 0.7 of the mean miss) also fails it even when the overall numbers clear
the bar (`chartfit_solve.sheet_shifts`). Airfield/runway positions are not a check -- DCS places
them off their real-world positions (user, 2026-12-12).

**How the fit is read** (U20 correction 6, 2026-12-14). `chartlines.py` surveys the chart once (cached)
and says which cells share a paper sheet; `graticule.py` then reads every cell's corners, sides and
minute ticks straight off the picture, starting from the rough per-cell fit (`rough_fits`, never the
chart-wide projection: it is off by more than the distance to the next tick row in places). Where the
picture itself is cut (`chartlines.detect_cuts`; Syria 32m: image row 24576) a cell gets one fit per
side, each with a `clip`, and the runtime fit one piece per side.

**Accuracy, Syria 32m** (measured against the picture, not between cells): at the 17,270 printed
minute ticks 55 m typical and about 210 m for 90%; at the half-degree lines inside the cells, which
the fit never uses, 72 m typical and about 280 m for 90%. 111 of 136 cell parts are `good`; the
report names the rest. `good`
is median <= 50 m and **95% of stations** <= 150 m; the maximum is always reported beside it.
**Judge a change by close-ups of the final fit drawn on the picture**, not by `good` counts or the
navaid median: two earlier corner readers passed both while being up to 2.4 km off.

## Tech stack

- Python 3.11+, fully type-hinted, `mypy --strict` (`pyproject.toml`).
- Formatter/linter: `ruff format` / `ruff check`.
- Test runner: `pytest`.
- Dependencies: `pillow` only (stdlib otherwise -- `zipfile`, `http.server.ThreadingHTTPServer`,
  `argparse`). No web framework, no GDAL/libvips/tile-server product.
- **DDS/DXT5 mip decode: `ddsmip.py`'s own byte-offset formula + Pillow's `Image.frombytes(...,
  "bcn", 3)` decoder** -- Pillow's DDS plugin only returns the base image (mip 0); every smaller
  mip sits at a computable offset immediately after it in the same contiguous block. See
  `ddsmip.py`'s module docstring and
  `.claude/agent-memory/architect/reference_pillow_dds_dxt5_write_and_mip_offsets.md`.
- **Cache: composed-tile JPEGs plus small-mip PNGs only, one shared 1GB cap** -- see `cache.py`'s
  module docstring for the full shape and why the plan's first ("every mip of every inflated
  entry") design was superseded.
- **Port 7801** -- 7800 was the plan's original choice but collides with audio-adapter's Piper TTS
  server on the same Windows box, missed by a `DEFAULT_PORT`-only grep since Piper's port lives in
  a bare URL string (`audio-adapter/src/tts_engine.py` `DEFAULT_PIPER_URL`); see `server.py`'s own
  `DEFAULT_PORT` comment for the corrected grep.
- **OpenSeadragon, vendored**: version **4.1.1** (released 2024-04-01, well over a few months old
  as the plan required). Fetched from the official npm package `openseadragon@4.1.1`
  (`https://registry.npmjs.org/openseadragon/-/openseadragon-4.1.1.tgz`) via `npm pack` -- the
  package's own `build/openseadragon/` output, not rebuilt locally. Vendored into
  `static/openseadragon/`: `openseadragon.min.js` and `images/` (the toolbar button sprites) only
  -- the non-minified `openseadragon.js` and both `.js.map` source maps were left out as dead
  weight for a vendored production asset. Licence: BSD-3-Clause, `static/openseadragon/LICENSE.txt`
  (fetched from the same package, `LICENSE.txt` at its root).

## Commands

```sh
ruff format raster-chart-viewer/src raster-chart-viewer/tests   # format
ruff check raster-chart-viewer/src raster-chart-viewer/tests    # lint
cd raster-chart-viewer && .venv/bin/mypy src                     # type check (strict) -- CWD-only config discovery, see below
pytest raster-chart-viewer/tests -q                               # test
```

**`mypy` must run from inside the subproject.** Its config discovery is CWD-only, so
`mypy raster-chart-viewer/src` from the repo root silently drops `strict` and the CWD-relative
`mypy_path` (root `CLAUDE.md`, "Subprojects"). See `world-model/CLAUDE.md`'s own note for the
measured case this mirrors.

Run a single test: `pytest raster-chart-viewer/tests/test_file.py::test_name -q`.

`drawing.js`'s pure core (no DOM) has its own suite, run with Node's built-in test runner --
`node --test raster-chart-viewer/tests/js/*.test.mjs` (a bare directory path has been observed to
fail to discover the `.mjs` files on this Node version; the glob form works). No new dependency:
`node --check` on `static/drawing.js` and on the page's inline script is the same syntax check
already used for `index.html`.

`raster-chart-viewer/.venv` is this subproject's own venv (module-independence rule, root
`CLAUDE.md`) -- reinstall with:

```sh
python3 -m venv raster-chart-viewer/.venv
raster-chart-viewer/.venv/bin/pip install "pillow>=9.1" "ruff==0.16.6" "mypy==2.3.1" "pytest==9.1.1"
```

## Testing

- No live DCS, no network, no real `rasterCharts.zip` anywhere in the test suite -- mirrors
  `aircraft-layer`'s "fixture-based unit tests, no live DCS needed" pattern for everything except
  the one live check (Stage 7, this feature's only manual acceptance step).
- `tests/fixtures/synthetic_dds.py` builds a multi-mip DXT5 DDS entirely with Pillow (no hand-built
  block bytes) -- see its module docstring for the exact method. `tests/fixtures/
  fake_terrain_trees.py` builds temp directory trees mimicking both the single-zip and Caucasus
  zip-per-sheet layouts.
- **Never commit chart images or anything decoded from real DCS files.** They belong to Eagle
  Dynamics. Every test fixture is synthetic.
- `tests/test_server.py` spins up a real `RasterChartViewerServer` on an OS-assigned port in a
  background thread, mirroring `aircraft-layer/tests/test_api.py`'s own pattern; also covers the
  full HQ-sheet lifecycle end to end (create/marks/publish/poll/bin, atomic batches, NaN/Infinity
  rejection, an oversized body, persistence across a restart).
- **HQ chart layers (plan Stage 3, [[RC-4]])**: `tests/test_chartfit.py` and `tests/test_sheets.py`
  use a **synthetic `ChartFit`** (an identity-scale piece over a plain box) rather than a real fit
  file, so a test never depends on a real fit (`tests/test_committed_fits.py` alone loads the
committed ones) -- so a server with no fit
  for a terrain/tier must answer `409 terrain_not_fitted` rather than guess; `test_server.py`'s
  `hq_server` fixture writes its own synthetic `fits/Syria-32m.json` the same way. `api_point_to_xz`'s axis-renaming (`.miz`
  `y` -> DCS `z`) is pinned against a real, already-in-repo beacon
  (`world-model/src/dcs_data/beacons.py`'s own module docstring example), not an invented one.
- The viewer page (`static/index.html`) has no automated UI test -- Stage 5's own acceptance is a
  one-time manual browser check (consistent with this project's js-light posture), done here as a
  real-server smoke test (every endpoint the page calls, served end-to-end) plus a `node --check`
  syntax check on the inline script, not a full browser render.
- **`static/wear.js` (RC-3 T24)** -- the shared worn look of the ruler, harppi and rose (a seeded,
  seamless scratch/stain texture fixed to each tool, and the slanted drafting font for their
  numbers). Browser-only drawing with no pure core, so no node test; checked by screenshot.
- **`static/textures/` (RC-3 U43/U44)** -- the user's own picture files: `harppi/` (arms, head,
  arc, three pens -- the pens also draw the toolbox's pen pictures), `ruler/ruler.png`, and
  `toolbox/tool_box.png` (cropped to its opaque area; a CSS 9-slice border image). Loaded at run
  time from the viewer's own server. Each picture's alignment points are constants in its module
  (`HARPPI_TEXTURES` in harppi.js, `RULER_TEXTURE` in ruler.js; the toolbox's slice sizes in
  index.html), measured from the files; a replaced picture with different framing needs them
  re-measured. Never DCS-derived images.
- **`static/drawing.js` (RC-2), `static/chart-tools.js`, `static/ruler.js`, `static/harppi.js`,
  `static/rose.js`, `static/toolbox.js`, `static/config-comments.js` and `static/wheel-pan.js` (RC-3) are the exception**: their DOM/OpenSeadragon (or, for the chart
  tools, DOM/pointer; for wheel-pan, DOM/wheel-event) wiring is still manual-only, but the pure
  core underneath each (drawing: layer/stroke list, undo/clear, point thinning, screen-width maths,
  eraser strokes (eraser-spec.md E1-E4: stored per layer with their own width, the
  `eraser.width_km` config parse, and the eraser's key),
  JSON serialize/parse with pre-layers migration (U24), the marker-snap-to-ruler-edge
  geometry/state machine (snap-spec.md: `projectPointOnSegment`, `distanceBetweenPoints`,
  `snapStateFromCandidate`, `advanceSnap`, `setSnappedEndpoint`), and the harppi's own narrow
  interface onto an externally-driven stroke (`beginExternalStroke`/`extendExternalStroke`/
  `endExternalStroke`, harppi-spec.md) -- the last is a thin DOM-gated pass-through, not separately
  unit-tested, same convention as every other guarded controller method in this file; chart-tools:
  point-in-rect and z-order bookkeeping shared by every chart tool, plus the same marker-snap
  geometry's cross-instance aggregation (`projectPointOnSegment`, `distanceToEdge`,
  `pickNearestEdge` -- duplicated from drawing.js's own, each pure-core module staying
  self-contained rather than cross-requiring in the browser); ruler: its tick list, the
  tools-config.json ruler parse with its fallback (U27), its two end handles' hit-testing and
  rotate-about-the-other-end geometry (U19), and its own snap/leave distances
  (`snapDistancesForWidth`, snap-spec.md); harppi: the needle/marker/hinge geometry (an isoceles
  triangle of fixed arm length, derived from the configured maximum spread, harppi-spec.md
  H1/H5-H8), its part-based hit zones (H20: pen, hinge/grip, scale band, needle arm, pen arm),
  the Shift-drag arm-spot solve (H21), and the engraved bow's km scale; rose: the
  tools-config.json rose parse with its fallback, the fixed 1/5/10 deg engraving and labels, the
  on-screen tick culling, hit-testing, Shift-drag rotation about the centre and the restored-radius
  bound (compass-rose-spec.md R2-R5); wheel-pan: the touchpad-vs-mouse-wheel classification
  heuristic and its gesture latch, 2026-12-09 feedback; **`static/hq-sheets.js` (RC-4, plan Stage
  4)**: `parseServerSheets`/`mergeSheets` -- validates the server's `GET .../sheets` JSON with its
  own duplicated copy of drawing.js's mark rules (same self-contained-module reasoning as
  chart-tools.js's geometry duplication: this file's tests stay independent of drawing.js's), and
  merges a newly-published sheet into the store at the **bottom** of the layer stack, visible,
  never the active layer (U2); the poll loop and the actual store mutation (through
  drawingController's own `hqMergeTarget`/`finishHqMerge`/`hasActiveStroke`) are DOM-gated and
  untested here, same convention as every other controller method) has no DOM and is unit-tested
  with Node's built-in `node --test` against `tests/js/drawing.test.mjs`, `tests/js/chart-tools.test.mjs`,
  `tests/js/ruler.test.mjs`, `tests/js/harppi.test.mjs`, `tests/js/rose.test.mjs`, `tests/js/toolbox.test.mjs`,
  `tests/js/wheel-pan.test.mjs` and `tests/js/hq-sheets.test.mjs` -- see
  Commands above for the exact invocation. No new dependency: Node is already used for
  `node --check`.

## Structure

- `src/raster_chart_viewer/` -- `tilename.py` (the universal filename regex, `TileKey`),
  `discovery.py` (walks `Mods/terrains/*/RasterCharts/`, single-zip and Caucasus zip-per-sheet
  layouts unified once the right zip paths are found -- scale/sheet always come from entry names,
  never zip/folder names), `mosaic.py` (sheet/level -> tile-grid coordinate math, pinned against the
  research note's Syria 32m convention), `ddsmip.py` (mip byte-offset formula + decode),
  `cache.py` (disk cache + tile composition), `server.py` (`RasterChartViewerServer`,
  `ThreadingHTTPServer`, the `/api/v1/...` HQ-sheet and mission chart-layer routes, see "API"
  below), `sheets.py` (RC-4, plan Stage 3; re-keyed from per-terrain to per-mission short key, RC-5
  Stage 4: `SheetStore` -- one per mission, lock-guarded, persisted as
  `<state-dir>/hq-sheets-<key>.json` via atomic `os.replace` (`terrain` kept as a field, set once
  on a key's first sheet and read back on restart to resolve the fit); mark validation/conversion
  through `ChartFit`; the draft/published/binned lifecycle, the per-mission revision counter, and
  the never-auto-evict published-sheet cap, see its own module docstring), `mission_layers.py`
  (RC-5 Stage 2: `MissionLayerStore` -- one per mission short key, the shared store for a
  mission's drawn chart layers/strokes; writes are operations (`add_layer`/`delete_layer`/
  `rename_layer`/`move_layer`/`set_layer_visible`/`add_stroke`/`delete_stroke`), reads are a
  whole-document snapshot; lazily created on disk only by a first successful `apply_ops`, same
  atomic-write/restart-scan discipline as `sheets.py`; see its own module docstring for the bounds
  and why layer/stroke ids are client-minted, never server-assigned), `chartfit.py` (RC-4,
  plan Stage 3: `ChartFit`/`AffinePiece` -- the runtime chart<->DCS x/z mapping `sheets.py` and
  `send_test_sheet.py --fit-check` both read; `load_fit(path)` raises on a malformed file, but
  `load_fits_dir` catches that per file and only logs and skips it, so one bad fit file never
  takes the whole server down), `__main__.py`
  (CLI entry point, `--fits-dir`/`--state-dir`).
- `static/` -- `index.html` (the OpenSeadragon viewer page: terrain/tier pickers, a custom
  plain-object `TileSource` against this server's own endpoints; `?mission=<12-hex key>`, RC-5
  Stage 3, read once at load -- a malformed value falls back silently to standalone mode with a
  console warning, U2), `drawing.js` (RC-2/RC-3: freehand
  marker drawing over the 32m tier, organised into layers (U24; since L1-L5 a left-edge bar of
  vertical tabs: a click switches a layer on/off (its film sheet slides on/off, tilting as it is pulled off, L10/L17/L18), lines go on
  the top-most one that is on, a drag reorders, a drag onto the bar's bin deletes, a double-click
  renames; Undo (Ctrl/Cmd+Z only) acts on that layer only; no Clear button; tools are never on a layer) -- a DOM-free core (now
  including the layer list and its localStorage format (RC-5: moved from sessionStorage, Stage 1),
  with migration from the pre-layers bare stroke array, the RC-3 next-stage
  marker-snap-to-ruler-edge geometry/state machine (snap-spec.md), and (RC-5 Stage 3) every
  stroke's own client-minted id plus `applyOpLocally`/`applyMissionSnapshot`, the mission-mode op
  vocabulary mirroring `mission_layers.py`'s own) plus the OpenSeadragon/DOM wiring on top --
  `?mission=<key>` (read once, index.html) switches a tab from localStorage to the shared,
  polled mission store (`bootstrapMission`/`pollMission`, every ~1.5 s); every local layer/stroke
  mutation is applied optimistically and sent as an op, and a poll's snapshot is deferred past an
  in-progress stroke and never undoes a not-yet-confirmed op of this device's own (main-loop
  amendment, 2026-12-15) -- see its own module docstring),
  `chart-tools.js` (RC-3, renamed from `glass-tools.js` 2026-12-08 once the "glass" (screen-fixed)
  anchoring model was abandoned for chart-anchored tools, U20: the handling shared by every chart
  tool -- the per-kind instance registry (U22: several instances of a kind, added/removed by hand,
  not one-of-each), a generic move-or-rotate-by-handle gesture state machine running in *chart*
  coordinates, and the press-priority arbitration across every registered instance, all
  hit-tested in pure script against the chart-space pointer position (never the DOM); every
  instance paints onto one shared `#tools-overlay` canvas via the viewport's own chart->screen
  projection, the same mechanism `drawing.js` uses for a stroke -- not a per-tool DOM element; RC-3
  next stage, snap-spec.md: also aggregates every instance's own `snapEdge()` into
  `findNearestSnapEdge`, drawing.js's narrow interface onto "is there a nearby ticked edge", and
  resolves the one priority conflict between a marker press and a ruler-body-move press over the
  same point, see `onPointerDownCapture`'s own comment).
  `ruler.js` (RC-3: the ruler -- a chart tool whose length and major/minor tick intervals come from
  the first ruler in the user-edited `static/tools-config.json` (U27; built-in 10 km / 1 km / 500 m
  fallback, U26; fixed engraving, not adaptive), supplying its own hit-test/handle-drag/draw (now
  including km numbers at its major ticks, 2026-12-09 feedback), its two end handles (U19:
  dragging one rotates the ruler about the other, which stays fixed), and (RC-3 next stage,
  snap-spec.md) its own `snapEdge()` -- the ticked edge (`engravedEdgeLine`) plus snap/leave
  distances (half the ruler's width to start snapping, one full width to leave,
  `snapDistancesForWidth`) -- on top of `chart-tools.js`'s handling; see both modules' own
  docstrings), `harppi.js` (RC-3: the drawing compass -- a chart tool whose needle (chart-tools.js's
  `center`), bearing (`angleDeg`) and spread (`lengthPx`, reusing the ruler's own storage slot for
  a different quantity) describe an isoceles triangle with the marker and the hinge, both derived,
  never stored (harppi-spec.md H1/H6); the arm length is derived from the configured maximum
  spread in `static/tools-config.json`'s new `harppis` list (H8; built-in 40 km max / 0.5 km step
  fallback) and read live, not baked into an instance, so existing harppis keep their own spread
  and take a later config's arm length/scale the same way a ruler keeps its own length and takes
  new ticks; four hit zones -- needle ("body", chart-tools.js's existing generic move gesture, H6),
  marker (swings about the needle and draws an arc into drawing.js's active stroke while held,
  H6), pivot/"top" (swings without drawing, H6) and the yellow hinge circle (sets the spread with
  the needle and bearing fixed, H5) -- which needed chart-tools.js's gesture dispatch generalised
  (a tool's `handleDrag` now receives the whole hit-test zone, not just the ruler's `end` index,
  and may also return `lengthPx`; two new optional hooks, `handleDragStart`/`handleDragEnd`, fire
  once each as a "handle" gesture starts/ends) and a new narrow interface into `drawing.js`
  (`beginExternalStroke`/`extendExternalStroke`/`endExternalStroke`) for the marker-end drag's own
  stroke; see harppi.js's own module docstring for the full account, including why two-finger
  touch-sets-spread (H3) is not implemented), `wheel-pan.js` (RC-3, 2026-12-09 feedback: a Mac
  touchpad two-finger scroll pans the chart instead of zooming it, via a capture-phase `wheel`
  listener on `#chart-area`; a touchpad pinch, detected by `ctrlKey`, and an ordinary mouse wheel
  are left untouched and keep zooming), `rose.js` (RC-3: the compass rose -- a
  chart tool whose radius rides in the shared `lengthPx` slot; the whole disc is the body, Shift-drag
  turns it about its centre through chart-tools.js's `shiftDragStart`/`shiftDrag` hooks; radius and
  number size from `tools-config.json`'s `roses` list, compass-rose-spec.md R2-R5),
  `config-comments.js` (RC-3 U29: strips `/* */` and `//`
  comments from `tools-config.json`, which documents its own fields in a block comment, before
  `JSON.parse`; markers inside strings are kept, an unterminated block is an error),
  `hq-sheets.js` (RC-4, plan Stage 4; re-keyed from per-terrain to per-mission, RC-5 Stage 4:
  polls `GET /api/v1/missions/<key>/sheets?since=<rev>` while the tier is `32m` *and* a mission
  key is set (gated off entirely in standalone mode -- an HQ sheet is Mission Interpreter content,
  meaningless without one), and merges a newly-published sheet into `drawing.js`'s store as a new
  bottom-of-stack layer, U2 -- see its own module docstring for why the mark-parsing rules are
  duplicated from `drawing.js` rather than required cross-module, and for the store-mutation
  narrow door it goes through) and
  `openseadragon/` (vendored release, see Tech stack above).
- `tools/send_test_sheet.py` (RC-4, plan Stage 3/4/5; RC-5 Stage 4 adds `--mission`) -- stdlib-only
  (`urllib.request`), the Mission Interpreter's stand-in until it exists: `--mission <12-hex key>`
  (required) picks which mission the sheet belongs to, validated client-side before the first
  request; `--terrain` still picks the fit, but is only consulted by the server the first time
  `--mission`'s key gets a sheet. `--route` sends a numbered waypoint circle/label/polyline sheet
  from a JSON list of `[x, y]` points; `--fit-check --points
  POINTS.json` lays one circle and label per acceptance-role record in POINTS.json (`fit_chart.py
  fit-points`'s own output -- Stage 2.6; `--points` is required, since U12 means there is no
  committed default any more), refusing cleanly with no traceback if that file is missing or has
  no qualifying record. Every send is capped at `MARKS_PER_BATCH` (500, mirroring `sheets.
  MARKS_PER_SHEET_MAX` -- this script imports no in-repo package, so it cannot read that constant
  directly). Like `world-model/tools/` and the other subprojects' `tools/`, this is a one-off desk
  script, not part of the canonical `ruff`/`mypy` invocation in Commands above -- checked anyway as
  a matter of course, not because the subproject's own convention requires it.
- `tests/` -- one test module per `src/` module (including `test_mission_layers.py`, RC-5 Stage
  2), plus `tests/fixtures/` (synthetic DDS + fake terrain tree builders, never real DCS data);
  `tests/js/` -- Node's own test runner against `drawing.js`'s, `chart-tools.js`'s, `ruler.js`'s,
  `harppi.js`'s, `rose.js`'s, `toolbox.js`'s, `config-comments.js`'s, `wheel-pan.js`'s and
  `hq-sheets.js`'s pure cores (see Commands/Testing above).
- `research/` -- dated findings from DCS RasterCharts investigation (root `CLAUDE.md`'s
  "investigator" section). `2026-11-16-rastercharts-all-terrains-recon.md` is the authority on file
  layout, naming, the sheet mosaic, and timing.

## API

HQ chart layers (plan Stage 3/4, [[RC-4]]; re-keyed from per-terrain to per-mission, RC-5 Stage
4). Full contract (status codes, bounds, provenance fields) is `plans/hq-chart-layers/plan.md`'s
own "Server API" / "Bounds" sections -- this is an index, not a restatement. Every route's
`<key>` is a mission short key (12 lowercase hex characters); a malformed one is `400` on every
route below, never 404:

- `POST /api/v1/missions/<key>/sheets` -- create a draft. `terrain` is a body field, consulted
  only the first time this key gets a sheet (a mission is always exactly one terrain, plan
  Decisions) -- a later create for the same key keeps using the store/fit it already has, even if
  the body names a different terrain. `404` unknown terrain, `409 terrain_not_fitted` with no fit
  file for that terrain's `32m` tier, `429 too_many_sheets` at the draft or published cap.
- `POST /api/v1/sheets/<id>/marks` -- add marks to a draft, atomically (one bad mark stores none,
  `422` with the failing `mark_index` and `reason`).
  A *closed* polyline (last point equal to the first) may carry `"fill": "backdrop"`: the page paints
  a translucent white backdrop under it ([[MI-B12]], 2026-12-16). Fills are named by the page
  (`ALLOWED_FILLS`), never a caller colour or alpha.
- `POST /api/v1/sheets/<id>/publish` -- `409 no_marks` with none added yet.
- `GET /api/v1/missions/<key>/sheets?since=<rev>` -- `{"revision": n}` only when unchanged;
  otherwise every published sheet with `marks_px` (chart px, ready to draw) and the fit's own
  `confidence`. Never includes a draft. A key with no store yet (no sheet ever created for it)
  answers `{"revision": 0}`, never an error.
- `POST /api/v1/sheets/<id>/bin` -- idempotent; stops further delivery (U4) but never retracts a
  sheet already merged into an open tab.
- `DELETE /api/v1/sheets/<id>` -- a draft only (`409` once published).

Kneeboard sync: mission chart layers/drawings (plan Stage 2, [[RC-5]], `mission_layers.py`'s own
module docstring has the full account). **Writes are operations, reads are a whole-document
snapshot** -- a layer/stroke id is always client-minted, never server-assigned:

- `POST /api/v1/missions/<key>/ops` -- apply a batch of ops (`{"ops": [...]}`, at most
  `MAX_OPS_PER_BATCH`); one bad op stores none of the batch, `422 invalid_op` with the failing
  `op_index` and `reason`. `404 mission_layers_not_enabled` if the server has no `--state-dir`.
  Lazily creates the on-disk store only on a *successful* batch -- a GET never does. Returns
  `{"revision": n}` on success.
- `GET /api/v1/missions/<key>/layers?since=<rev>` -- `{"revision": n}` only when unchanged;
  otherwise the whole document (`{"revision": n, "layers": [...]}`). An unseen key answers the
  fresh single-layer document (`{"revision": 0, "layers": [{"id": "L1", ...}]}`), never an error.

Every route rejects NaN/Infinity in its JSON body as `400` (root `CLAUDE.md`'s "every float that
crosses a boundary" rule) and drains an over-cap body before answering, so the client sees the
clean error rather than a connection reset.
