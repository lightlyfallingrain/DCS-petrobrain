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
clicks, never committed (U12: a fit is a measurement of Eagle Dynamics' own chart pictures, so it
stays on the user's machine, in `<state-dir>/fits/` by default -- `--fits-dir` on both the server
and the tool). The procedure, in order, all from `raster-chart-viewer/` with `fit_chart.py`'s own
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

**The graticule fit's own accuracy is a chart-wide, non-seam corner-disagreement number, not a
single "~N m" figure** -- a per-cell held-out check only ever scores a side against its own real
samples, so it cannot see a corner two cells reach differently. **U20 correction 4 (2026-12-14)
reads each cell's own corner directly from the chart** (`chartlines.read_corners`,
`paper_sheets.resolve_corners` -- replacing U20 correction 3's extrapolate-then-pool
`chartlines.crossing_measurements` outright) rather than extrapolating it from each side's own far
chord. Verified on the real Syria 32m survey at the time: 99 of 102 interior whole-degree
crossings resolved to a directly measured, cross-cell-consistent position, and the navaid gate's
own median improved 663 m -> 525 m -- **but correction 4's own "corner reading is verified sound"
and "the good-cell collapse is the single-bow model" were both wrong**, per the user's own check
against the picture; **U20 correction 5 (2026-12-14)** found two real, separate causes:

1. The shipped reader collapsed every corner search to its single top-scoring candidate before
   `resolve_corners` ever voted, so a tick row, a road, a grid line or the wrong sheet's own line
   could win outright with nothing left to recover with -- fixed by carrying every candidate
   through (`CornerRead.xs`/`.ys`, `_vote` restored to the prototype's own multi-candidate,
   distinct-member-count scoring), plus evidence-based splitting of a border group the stored label
   says is `not_seam` but the picture shows is a real border (`paper_sheets._evidence_groups`).
2. The chart picture itself is cut at image row 24576 -- a whole-mosaic scan join where meridians
   step sideways and content repeats, independent of any seam -- which breaks the 13 cells across
   row 32N-33N it crosses, which no corner-reading fix reaches. Detected generically
   (`chartlines.detect_cuts`, stored on `Survey.cuts`, reported in `calibration_report`'s "image
   cuts" section via `chartlines.cells_crossing_cut`); **splitting those 13 cells into their own
   per-side pieces is not yet built** -- scoped out on cost/benefit, not attempted and abandoned.

Full account, including a seeded-prior detour tried and reverted (a better prior only moved which
side of an ambiguous vertex read wrong, never removed the ambiguity): `plans/hq-chart-layers
/plan.md`'s dated "U20 correction 4"/"U20 correction 5" notes and `plans/hq-chart-layers
/implementation.md`'s matching sections. **Chart-wide per-cell `good` count is still not the right
summary of either correction** -- the collapse has three contributors (a corner now correctly
pinned can itself newly fail a held-out check the way a genuine jog always could; the 13 cut-crossed
cells; the open bow-model/verdict tension correction 4 already flagged), not separated out by this
pass. Re-measure with `chartlines.corner_quality_report` (scored against `read_corners`'s own
per-cell reads) rather than quoting a past held-out median as if it held everywhere.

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
  file, which (U12) is never committed and is machine-local in any case -- so a server with no fit
  for a terrain/tier must answer `409 terrain_not_fitted` rather than guess; `test_server.py`'s
  `hq_server` fixture writes its own synthetic `fits/syria-32m.json` the same way. `api_point_to_xz`'s axis-renaming (`.miz`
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
  `ThreadingHTTPServer`, the `/api/v1/...` HQ-sheet routes, see "API" below), `sheets.py` (RC-4,
  plan Stage 3: `SheetStore` -- one per terrain, lock-guarded, persisted as
  `<state-dir>/hq-sheets-<terrain>.json` via atomic `os.replace`; mark validation/conversion
  through `ChartFit`; the draft/published/binned lifecycle, the per-terrain revision counter, and
  the never-auto-evict published-sheet cap, see its own module docstring), `chartfit.py` (RC-4,
  plan Stage 3: `ChartFit`/`AffinePiece` -- the runtime chart<->DCS x/z mapping `sheets.py` and
  `send_test_sheet.py --fit-check` both read; `load_fit(path)` raises on a malformed file, but
  `load_fits_dir` catches that per file and only logs and skips it, so one bad fit file never
  takes the whole server down), `__main__.py`
  (CLI entry point, `--fits-dir`/`--state-dir`).
- `static/` -- `index.html` (the OpenSeadragon viewer page: terrain/tier pickers, a custom
  plain-object `TileSource` against this server's own endpoints), `drawing.js` (RC-2/RC-3: freehand
  marker drawing over the 32m tier, organised into layers (U24; since L1-L5 a left-edge bar of
  vertical tabs: a click switches a layer on/off (its film sheet slides on/off, tilting as it is pulled off, L10/L17/L18), lines go on
  the top-most one that is on, a drag reorders, a drag onto the bar's bin deletes, a double-click
  renames; Undo (Ctrl/Cmd+Z only) acts on that layer only; no Clear button; tools are never on a layer) -- a DOM-free core (now
  including the layer list and its sessionStorage format, with migration from the pre-layers bare
  stroke array, and the RC-3 next-stage marker-snap-to-ruler-edge geometry/state machine,
  snap-spec.md) plus the OpenSeadragon/DOM wiring on top, see its own module docstring),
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
  `hq-sheets.js` (RC-4, plan Stage 4: polls `GET /api/v1/terrains/<terrain>/sheets?since=<rev>`
  for the open terrain while its tier is `32m`, and merges a newly-published sheet into
  `drawing.js`'s store as a new bottom-of-stack layer, U2 -- see its own module docstring for why
  the mark-parsing rules are duplicated from `drawing.js` rather than required cross-module, and
  for the store-mutation narrow door it goes through) and
  `openseadragon/` (vendored release, see Tech stack above).
- `tools/send_test_sheet.py` (RC-4, plan Stage 3/4/5) -- stdlib-only (`urllib.request`), the
  Mission Interpreter's stand-in until it exists: `--route` sends a numbered waypoint
  circle/label/polyline sheet from a JSON list of `[x, y]` points; `--fit-check --points
  POINTS.json` lays one circle and label per acceptance-role record in POINTS.json (`fit_chart.py
  fit-points`'s own output -- Stage 2.6; `--points` is required, since U12 means there is no
  committed default any more), refusing cleanly with no traceback if that file is missing or has
  no qualifying record. Every send is capped at `MARKS_PER_BATCH` (500, mirroring `sheets.
  MARKS_PER_SHEET_MAX` -- this script imports no in-repo package, so it cannot read that constant
  directly). Like `world-model/tools/` and the other subprojects' `tools/`, this is a one-off desk
  script, not part of the canonical `ruff`/`mypy` invocation in Commands above -- checked anyway as
  a matter of course, not because the subproject's own convention requires it.
- `tests/` -- one test module per `src/` module, plus `tests/fixtures/` (synthetic DDS + fake
  terrain tree builders, never real DCS data); `tests/js/` -- Node's own test runner against
  `drawing.js`'s, `chart-tools.js`'s, `ruler.js`'s, `harppi.js`'s, `rose.js`'s, `toolbox.js`'s, `config-comments.js`'s,
  `wheel-pan.js`'s and `hq-sheets.js`'s pure cores
  (see Commands/Testing above).
- `research/` -- dated findings from DCS RasterCharts investigation (root `CLAUDE.md`'s
  "investigator" section). `2026-11-16-rastercharts-all-terrains-recon.md` is the authority on file
  layout, naming, the sheet mosaic, and timing.

## API

HQ chart layers (plan Stage 3/4, [[RC-4]]). Full contract (status codes, bounds, provenance
fields) is `plans/hq-chart-layers/plan.md`'s own "Server API" / "Bounds" sections -- this is an
index, not a restatement:

- `POST /api/v1/terrains/<terrain>/sheets` -- create a draft (`404` unknown terrain, `409
  terrain_not_fitted` with no fit file for that terrain's `32m` tier, `429 too_many_sheets` at the
  draft or published cap).
- `POST /api/v1/sheets/<id>/marks` -- add marks to a draft, atomically (one bad mark stores none,
  `422` with the failing `mark_index` and `reason`).
- `POST /api/v1/sheets/<id>/publish` -- `409 no_marks` with none added yet.
- `GET /api/v1/terrains/<terrain>/sheets?since=<rev>` -- `{"revision": n}` only when unchanged;
  otherwise every published sheet with `marks_px` (chart px, ready to draw) and the fit's own
  `confidence`. Never includes a draft.
- `POST /api/v1/sheets/<id>/bin` -- idempotent; stops further delivery (U4) but never retracts a
  sheet already merged into an open tab.
- `DELETE /api/v1/sheets/<id>` -- a draft only (`409` once published).

Every route rejects NaN/Infinity in its JSON body as `400` (root `CLAUDE.md`'s "every float that
crosses a boundary" rule) and drains an over-cap body before answering, so the client sees the
clean error rather than a connection reset.
