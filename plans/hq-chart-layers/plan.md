# HQ chart layers — plan ([[RC-4]])

DCS World video game add-on. Architect pass, 2026-12-10, on branch `feature/hq-chart-layers`
(base `73a526fd`). Inputs: `explore-notes.md` (three rounds, the user's words), `alignment.md`
(goal check, E1–E10), `raster-chart-viewer/research/2026-12-10-chart-point-to-mgrs.md`,
`raster-chart-viewer/research/2026-12-08-chart-scale-mgrs.md`, the world-model M1/M2 research on
the Syria projection and the old 64m registration.

**Recommend an opus re-run of this plan's Stage 2 (the chart fit) before it is built.** It is the
coordinate-system design part, and the one part whose cost depends on a fact nobody has measured
yet (see "Effort/value" below). Stages 1, 3 and 4 are routine.

### Goal

Let the Mission Interpreter, later, lay a **sheet of transparent film drawn by HQ** onto the
viewer's 32m chart through a generic REST API. The API takes DCS map coordinates, colour and
shape. The sheet arrives whole, slides on, and is then an ordinary layer. Under it sits a shared
coordinate library and a chart-pixel <-> DCS x/z fit for Syria, good to ~100 m against the DCS
features the pilot actually sees.

### Effort/value, before the plan

The library (Stage 1) and the viewer API (Stages 3–4) are ordinary work. **The fit (Stage 2) is
the risk.** Its cost depends on one unmeasured fact: whether DCS's terrain features sit within
~100 m of where the scanned real-world chart prints them.

- **If they do** (DCS is built on real geography, and the confirmed tmerc maps x/z to true
  lat/lon), a fit to the chart's printed graticule and grid, checked against DCS features, is a
  few hundred lines of tool plus an afternoon of picking points.
- **If they do not**, there is no global fix. M1 measured DCS airbase reference points 1.0–1.3 km
  from published ARPs, in varying directions
  (`world-model/research/2026-09-03-m1-coordinate-transform-verification.md` Finding 3). That was
  most likely a difference in which point is the reference, but it was never ruled out as terrain
  placement. Then ~100 m needs a **dense, feature-anchored correction**: many DCS feature <-> chart
  feature pairs (navaids, runways, road junctions) and a local warp. That is several times the
  work, and the pairs are picked by eye.

So Stage 2 starts with a **measurement gate** (2a–2c), not the full fit. The gate costs about a
day, and it says which of the two worlds we are in before the expensive branch is committed. The
viewer API does not wait for it: it is built and tested against a synthetic fit.

**The 64m tier does not come cheaply.** It is a different chart series with a different grid ink
(`2026-12-08-chart-scale-mgrs.md` "Unresolved"), it needs its own control points, and drawing is
switched off on 64m anyway ([[RC-B2]]). It is left to RC-B2.

### Settled by the user (explore round 3) — the plan builds these, does not reopen them

- **A second send makes a new sheet. Nothing is replaced.** The user deletes the old one. This
  supersedes the goal check's E6 ("one current route"), on purpose: the user's answer is the spec.
  E7 (the player's ink is never lost) then holds trivially, because nothing is ever overwritten.
- **HQ sheets live on the server. A binned sheet stays binned.**
- **Tap-for-MGRS is dropped.**
- **The start point is WP 0** (the caller's concern, not the viewer's).
- **The viewer only provides drawing support.** Content and colour are the caller's.

### Settled by this plan (local, reversible; flagged for the user to overrule)

- **Axis naming: the API takes `[x, y]` as DCS map coordinates, the `.miz`/Mission Editor 2-D
  form.** `x` is north and `y` is east, in metres. In the 3-D world (`Vec3`, world-model,
  body-layer) the same east axis is called `z`. Why `y`: the user's words (*"DCS x,y"*), and the
  caller (MI) holds `.miz` `x`/`y` already. The one mapping `y -> z` happens in one function on
  the server, `api_point_to_xz`, and is pinned by a test that uses a real beacon's `position`
  (whose `z` is the `.miz` `y`). A swapped axis would put Syria's points hundreds of km off chart
  and be rejected as off-chart, so the mapping cannot fail silently.
- **The page picks sheets up by polling, not SSE.** The server is `ThreadingHTTPServer`, so SSE
  would hold one thread per open tab for the whole flight. A poll every 5 s is one small JSON
  request when nothing changed (`{"revision": n}`), and the full list only after a change. A sheet
  taking 5 s to appear after "send" is invisible in practice, because send happens at the desk
  before flight.
- **The runtime viewer does not import the shared library.** The fit maps chart px <-> DCS x/z
  directly. Lat/lon and MGRS are needed only to *build* the fit, from the printed graticule and
  grid (`alignment.md` Finding 4). So the viewer server keeps its one dependency (Pillow). The
  Windows deployment (`raster-chart-viewer/README.md`, a Windows venv with Pillow) is unchanged.
  Only the offline fit tool imports `dcs_coords`.
- **Sheets persist on disk** in `--state-dir` (default `raster-chart-viewer/state/`, gitignored).
  So a send at the desk survives a viewer restart before flight (E4).
- **A bin on one device does not pull the sheet out of other tabs that already hold it.** It
  stops the server delivering it, so it never comes back on a new tab or device. The other tab
  keeps its copy and any ink drawn on it (E7). That tab's next bin also tells the server, which
  is harmless. See U4.

### Affected Modules / Files

**Stage 1 — shared coordinate library (new: `dcs-coords/`)**

- `dcs-coords/pyproject.toml`, `CLAUDE.md`, `README.md` — new. A library-only package `dcs_coords`
  with its own `.venv` and `ruff`/`mypy --strict`/`pytest`. `subprojects.sh --code` lists it as
  soon as `pyproject.toml` is committed. **No `ROADMAP/`** (U5): like `launcher`, it is tooling and
  has no milestones of its own. Its work is tracked on the consuming milestone ([[RC-4]]).
- `dcs-coords/src/dcs_coords/__init__.py` — `dcs_to_wgs84`, `wgs84_to_dcs`, moved verbatim from
  `world-model/src/coordinates/__init__.py`. That includes the `@cache`d transformers (implementer
  memory `project_pyproj_transformer_perf.md`) and the docstring stating that this is the single
  place coordinate math lives.
- `dcs-coords/src/dcs_coords/projections.py` — `TmercParams`, `THEATRE_PROJECTIONS`, `Confidence`,
  moved verbatim, every theatre with its `source`/`confidence`. Nothing is re-derived.
- `dcs-coords/src/dcs_coords/mgrs.py` — `wgs84_to_mgrs`, moved. Two additions:
  - `mgrs_to_wgs84(ref: str) -> tuple[float, float]`: parse zone, band, 100 km letters and digits;
    resolve the northing's 2,000 km ambiguity with the band; then go UTM -> lat/lon through
    pyproj. It raises `ValueError` on malformed or out-of-band input.
  - `wgs84_to_utm(lat, lon, zone: int | None = None)` and `utm_to_wgs84(zone, north, e, n)`. The
    fit needs a **forced** zone, because the chart prints both zone 36 and zone 37 grids near the
    boundary.
- `dcs-coords/src/dcs_coords/arrays.py` — `dcs_to_wgs84_array`, the only numpy user. It is a
  separate module so that the core needs only `pyproj`; only world-model imports it.
- `dcs-coords/tests/` — `test_coordinates.py` and `test_mgrs.py` move from world-model, with their
  control points. New round-trip tests cover `mgrs_to_wgs84(wgs84_to_mgrs(p))` within 1 m (digits
  = 5) at every theatre's origin, and a zone/band edge set (36/37 boundary, band S/T boundary in
  Syria, Kola's Norway exception).
- **Install, following the existing cross-subproject pattern** (body-layer <-> world-model):
  a relative path, not `pip install -e`. Consumers add `../dcs-coords/src` to `mypy_path`,
  pytest `pythonpath` and the run scripts' `PYTHONPATH`. Each consumer declares `pyproj>=3.6`
  itself, the same "transitive-but-explicit" rule `body-layer/pyproject.toml` already states.
  Why a path rather than an editable install: an editable install in the main checkout's venv
  points at the main checkout's source, so a worktree would silently test `main`'s library rather
  than its own. A relative path resolves inside whatever tree runs.
- `world-model/src/coordinates/` — **deleted, no re-export shim.** All ~25 import sites
  (`world-model/src`, `world-model/tools`, `world-model/tests`) become `from dcs_coords import …`
  or `from dcs_coords.arrays import …`. A shim would be a second name for one thing, which is the
  "two ways nobody decided on" root `CLAUDE.md` warns against, and the migration is mechanical.
  Also `world-model/pyproject.toml` (`mypy_path`, `pythonpath`, `known-first-party`),
  `world-model/CLAUDE.md` "Tech stack" (pyproj's home moves), and the docstring references to
  `coordinates.projections.THEATRE_PROJECTIONS` in `api/server.py`.
- `body-layer/src/body.py`, `mission_memory/{admission,marks}.py`, `perception/association.py`,
  `belief/mission_phase.py` (docstring), plus tests — imports. `body-layer/pyproject.toml`
  (`mypy_path`, `pythonpath`, `known-first-party`).
- `run-scripts/run-body-layer.sh`, `run-body-layer-debug-view.sh`, `run-world-model-api.sh`,
  `run-world-build.sh`, `body-layer/RUN.md`, `body-layer/CLAUDE.md` ("Omitting
  `../world-model/src`…"), `world-model/RUN.md` — `PYTHONPATH` gains `../dcs-coords/src`.
- `.claude/scripts/fast-tests.sh` — `PP` for world-model and body-layer gains `../dcs-coords/src`.
  This is the hard-coded path list the commit gate runs. Check `commit-quality-gate.sh` and
  `dod-check` for the same pattern; `grep -rn "world-model/src" .claude/` lists them.
- Root `CLAUDE.md` "Subprojects" — record the departure (see Invariants), and the one-line
  install pattern.
- `world-model/src/raster/registration.py` — **left alone.** It is the 64m sheet-aa provisional
  fit, used only by world-model tools and tests. Add one docstring line pointing at the new fit
  file, so that nobody mistakes it for the 32m answer.

**Stage 2 — chart fit (Syria, 32m tier)**

- `world-model/tools/export_chart_control_features.py` — new. It reads, read-only, the DCS
  features with DCS-authoritative x/z and writes them as JSON:
  - navaids from `beacons.lua`, through the existing `dcs_data.beacons` parser;
  - ILS/PRMG runway axes from `build.ingest_beacons`' pairing;
  - road junctions from a built `syria-full.sqlite`, if one is given;
  - runway ends from a probe output, if the probe exists (2a).

  Each record carries a `source` and `uncertainty_m`. It lives in world-model because those
  parsers live there. Its output crosses to the viewer **as a file**, not as an import.
- `world-model/tools/dcs-mission-probe/runway_probe.lua` — new, **only if 2a confirms**
  `Airbase.getRunways()` on DCS 2.9.32. It is a mission-scripting probe that writes to Saved
  Games, the same read-only shape as `coord_probe.lua`, and the user runs it on Windows.
- `raster-chart-viewer/src/raster_chart_viewer/chartfit.py` — new, the runtime half. It holds:
  - the `ChartFit` dataclass (`terrain`, `tier`, model, pieces, valid region, residual report,
    `source`, `confidence`, `dcs_version`), the same dataclass + `confidence` + `source` shape as
    `TmercParams` and `RasterRegistration`, which reviewer memory `provenance_confidence_pattern.md`
    names as the template;
  - `load_fit(path)`, which refuses a file that is malformed, has non-finite numbers, or reports a
    failed acceptance;
  - `xz_to_px(x, z) -> (px, py) | None` and `px_to_xz` (`None` outside the valid region);
  - `metres_to_px(at_x, at_z, metres)`, the local scale.

  Pure Python, no numpy, no pyproj.
- `raster-chart-viewer/src/raster_chart_viewer/chartfit_solve.py` — new, the offline half, also
  pure Python and unit-tested. It holds weighted least-squares affine, the piecewise-per-sheet
  model, spatially stratified hold-out selection, and the residual report (per kind, per sheet,
  median, 90th percentile, max).
- `raster-chart-viewer/tools/fit_chart.py` — new, the operator CLI. Subcommands:
  - `seed`: hand-read graticule crossings give a coarse affine.
  - `predict`: lists every whole-degree graticule crossing and every 10 km UTM crossing (forced
    zone), each predicted to chart px.
  - `refine`: local centroid on the decoded chart. Black for the graticule; teal for UTM, with the
    classifier and guided-stepper method of `2026-12-08-chart-scale-mgrs.md`. It accepts only
    clean crosses.
  - `crops`: writes PNGs to the scratch dir with the prediction marked, for by-eye picking of
    features and for spot checks. Never committed.
  - `solve`: fits each candidate model and reports the residuals.
  - `accept`: checks against the DCS features.
  - `write`: emits the fit file.

  It imports `dcs_coords` (`../dcs-coords/src` on `PYTHONPATH`) and the viewer's own
  `discovery`/`mosaic`/`ddsmip` to decode tiles from the install, read-only and in memory.
- `raster-chart-viewer/fits/syria-32m.json` — the fit, committed. Numbers only, with provenance.
- `raster-chart-viewer/fits/syria-32m.points.json` — the control points, committed. Each record
  has: id, kind (`graticule`/`utm`/`navaid`/`runway_end`/`runway_axis`/`road_junction`), chart px,
  DCS x/z, how x/z was obtained (`tmerc_from_printed_latlon`, `beacons.lua`, `getRunways`,
  `routes`), how px was obtained (`auto_centroid`/`by_eye`), role (`fit`/`holdout`/`acceptance`),
  and `uncertainty_m`. **No images.** Chart pictures belong to Eagle Dynamics
  (`raster-chart-viewer/CLAUDE.md`).
- `raster-chart-viewer/pyproject.toml` — an optional-dependency group `fit = ["pyproj>=3.6"]`
  for the tool. The server's runtime dependencies are unchanged.
- `raster-chart-viewer/research/2026-12-xx-syria-32m-chart-fit.md` — the measurement and the
  acceptance result.

**Stage 3 — server: sheet store and REST API**

- `raster-chart-viewer/src/raster_chart_viewer/sheets.py` — new. `SheetStore`, one per terrain,
  lock-guarded, persisted as `<state-dir>/hq-sheets-<terrain>.json` (atomic `os.replace`). Sheet
  states are `draft`, `published` and `binned`; a per-terrain `revision` counter; mark
  validation and conversion through `ChartFit`; bounds (below).
- `raster-chart-viewer/src/raster_chart_viewer/server.py` — `do_POST`/`do_DELETE`, a body-size
  cap, the new routes (below), and fit loading at construction. Every route outside `/api/` is
  unchanged.
- `raster-chart-viewer/src/raster_chart_viewer/__main__.py` — `--state-dir`, `--fits-dir`
  (default: the packaged `fits/`).
- `raster-chart-viewer/tools/send_test_sheet.py` — new, the stand-in for MI (stdlib
  `urllib.request`). Two modes:
  - `--route`: WP circles numbered from 0, joined by lines, from a JSON list of `[x, y]`;
  - `--fit-check`: one circle and label per acceptance feature from `syria-32m.points.json`, so
    the user can see the fit's quality on the chart.
- `.gitignore` — `raster-chart-viewer/state/`.

**Stage 4 — page: HQ marks, pickup, bin**

- `raster-chart-viewer/static/drawing.js`:
  - A layer gains optional `hq: {sheetId, marks}`. `marks` holds the three new mark kinds
    (`polyline`, `circle`, `text`) in chart px.
  - `drawLayer` paints `hq.marks` first and the layer's `strokes` after. So the eraser, which is
    a stroke drawn with `destination-out`, erases HQ ink like any ink, and Undo (strokes only)
    never removes HQ marks.
  - `parseStore`/`serializeStore` carry `hq` through, with the same defensive per-mark parsing as
    `parseStrokeList` (colour allow-list, finite numbers, bounds, text length).
  - A store-level `hqSeen: [sheetId…]`.
  - Text is drawn with `wear.js`'s drafting font where it is loaded, and plain sans-serif
    otherwise.
- `raster-chart-viewer/static/hq-sheets.js` — new.
  - A pure core: `mergeSheets(store, serverList) -> {added: [layerIds]}`, which adds each
    published sheet whose id is not in `hqSeen`, at the **bottom** of the stack and visible (U2), and records it in `hqSeen`;
    plus parsing of the server's JSON.
  - The DOM wiring: poll `GET …/sheets?since=<rev>` for the current terrain only, while the tier
    is `32m`; defer the merge while a stroke is in progress; start the L9 slide-on for each added
    layer.
- `raster-chart-viewer/static/index.html` — load `hq-sheets.js`. The layer bar's bin calls
  `POST …/sheets/<id>/bin` when the binned layer has `hq` (fire-and-forget; a failure is logged,
  and `hqSeen` still stops it returning in this tab).
- `raster-chart-viewer/tests/js/hq-sheets.test.mjs`, additions to `drawing.test.mjs`.
- `raster-chart-viewer/CLAUDE.md` — Structure, Testing, the API, and that the runtime still
  imports nothing from another subproject (the tool does).

### Design Overview (diagrams)

#### Who owns what

```mermaid
flowchart LR
  subgraph lib["dcs-coords (new library)"]
    P["THEATRE_PROJECTIONS<br/>tmerc per theatre<br/>source + confidence"]
    T["dcs_to_wgs84 / wgs84_to_dcs"]
    M["MGRS / UTM, both ways"]
  end
  subgraph wm["world-model"]
    WMQ["query, build, api<br/>(imports dcs_coords)"]
    EXP["tools/export_chart_control_features<br/>beacons.lua, ILS axes, junctions,<br/>runway probe output"]
  end
  BL["body-layer<br/>(imports dcs_coords + world-model)"]
  subgraph offline["raster-chart-viewer, offline tool"]
    FIT["tools/fit_chart.py<br/>seed, predict, refine,<br/>solve, accept, write"]
    PTS[("fits/syria-32m.points.json<br/>control points + provenance")]
    FF[("fits/syria-32m.json<br/>fit + residuals + confidence")]
  end
  subgraph runtime["raster-chart-viewer, runtime (Pillow only)"]
    CF["chartfit.py<br/>x/z to px, valid region"]
    SS["sheets.py SheetStore<br/>draft, published, binned<br/>per-terrain revision"]
    API["server.py /api/v1"]
    ST[("state/hq-sheets-&lt;terrain&gt;.json")]
  end
  subgraph page["browser page (any tab, any device)"]
    HQ["hq-sheets.js<br/>poll + merge"]
    DR["drawing.js store<br/>layers, strokes, hq marks<br/>(sessionStorage per tab)"]
  end
  CALLER["MI later; send_test_sheet.py now"]

  T --> FIT
  M --> FIT
  WMQ -.-> T
  BL -.-> T
  EXP -->|JSON file| PTS
  FIT --> PTS
  FIT --> FF
  FF --> CF
  CALLER -->|"DCS x,y + colour + shape"| API
  API --> SS
  SS --> CF
  SS <--> ST
  HQ -->|"GET sheets?since"| API
  HQ -->|"POST bin"| API
  HQ --> DR
```

What each part owns:
- **The caller** owns content and colour.
- **The server** owns the DCS -> chart conversion, refusal, and the sheet's lifecycle up to
  publish, plus the "binned" flag.
- **The page** owns everything after arrival: visibility, order, name, the player's ink.
- **No chart px leaves the server toward the caller, and no DCS x/z reaches the page.**

#### A send, from caller to page

```mermaid
sequenceDiagram
  participant C as Caller (MI / test script)
  participant S as Viewer server
  participant F as ChartFit (Syria 32m)
  participant P as Page (tablet)
  C->>S: POST /api/v1/terrains/Syria/sheets {name:"Route"}
  S-->>C: 201 {sheet_id, state:"draft", fit:{confidence, accept_median_m, accept_max_m}}
  Note over S: 409 terrain_not_fitted if no fit for Syria/32m
  C->>S: POST /api/v1/sheets/{id}/marks {marks:[circle, polyline, text...]}
  S->>F: each point: xz_to_px (y->z mapped once)
  F-->>S: px, or None if outside the valid region
  alt any point off-chart, non-finite, over bounds, or bad colour
    S-->>C: 422 {error, mark_index, reason}  (nothing stored from this batch)
  else all good
    S-->>C: 200 {marks_total}
  end
  C->>S: POST /api/v1/sheets/{id}/publish
  S-->>C: 200 {state:"published"}; revision += 1; persisted
  loop every 5 s, 32m tier open
    P->>S: GET /api/v1/terrains/Syria/sheets?since=rev
    S-->>P: {revision} unchanged, or {revision, sheets:[published, chart px]}
  end
  P->>P: mergeSheets: new id, not in hqSeen -> new layer at the BOTTOM (U2), visible, slides on
  Note over P: from here, an ordinary layer: toggle, slide, reorder, draw, erase, rename
  P->>S: POST /api/v1/sheets/{id}/bin  (when the player bins it)
  S-->>P: 200; never delivered again to any tab or device
```

#### Sheet lifecycle and the fields that move with it

```mermaid
stateDiagram-v2
  [*] --> draft: caller create
  draft --> draft: caller add marks (atomic batch)
  draft --> [*]: caller DELETE, or draft older than 1 h
  draft --> published: caller publish (needs at least 1 mark)
  published --> binned: page bin
  binned --> [*]: tombstone dropped when the store exceeds its cap (oldest first)
  note right of published: caller can no longer draw on it (409)
```

#### The coordinate chain: built once offline, applied at runtime

```mermaid
flowchart TB
  subgraph build["Offline, once per terrain and tier: fit_chart.py"]
    G1["printed graticule crossing<br/>(lat, lon) read from its label"] -->|"dcs_coords.wgs84_to_dcs<br/>(tmerc, confirmed 0.03 m)"| XZ1["DCS x/z"]
    G2["printed UTM 10 km crossing<br/>(zone, E, N), zone forced"] -->|"utm_to_wgs84, then wgs84_to_dcs"| XZ2["DCS x/z"]
    F1["DCS feature: navaid, runway end,<br/>road junction (DCS's own x/z)"] --> XZ3["DCS x/z"]
    PX["the same point's chart px<br/>(auto centroid, or by eye)"]
    XZ1 & XZ2 & XZ3 & PX --> SOLVE["least squares: affine,<br/>then per-sheet if needed"]
    SOLVE --> FILE[("syria-32m.json")]
  end
  subgraph run["Runtime: server, per mark"]
    IN["API [x, y]<br/>x north, y east (.miz)"] -->|"api_point_to_xz: z = y"| XZ["DCS x/z"]
    XZ -->|"ChartFit.xz_to_px"| OUT["chart px on the 32m mosaic"]
    XZ -->|"outside the valid region"| REJ["422 off_chart"]
  end
  FILE --> run
```

There is no lat/lon at runtime. A graticule point only gets DCS x/z through the confirmed tmerc.
A DCS feature already *is* DCS x/z, which is why it is the honest check (`alignment.md` Finding 3).

#### The fit procedure and its gate

```mermaid
flowchart TB
  A["2a recon: is getRunways available on 2.9.32?<br/>Which airfields and navaids does the 32m chart print?"] --> B
  B["2b grid fit: seed from 4+ hand-read crossings,<br/>predict + refine about 80 graticule and hundreds of UTM crossings,<br/>affine vs per-sheet affine, chosen on spatially held-out crossings"] --> C
  C["2c DCS-feature check: at least 12 features over at least 4 sheets, edges included.<br/>Residual = grid-fit px of the DCS x/z, minus the printed feature's px, in metres"] --> D{"median at most 100 m<br/>and every point at most 200 m? (U6)"}
  D -->|yes| W["write syria-32m.json, confidence provisional;<br/>Stage 5 flight check makes it confirmed"]
  D -->|"no, offset is coherent<br/>(similar vector within a sheet)"| E["2d feature-anchored correction:<br/>DCS features join the fit, per-sheet, weighted;<br/>re-check on held-out features"]
  D -->|"no, offset is irregular<br/>(changes direction within a few km)"| STOP["STOP: report to user with numbers and a picture.<br/>~100 m everywhere is not reachable without a dense warp (U1)"]
  E --> D2{"same criterion<br/>on held-out features"}
  D2 -->|yes| W
  D2 -->|no| STOP
```

### Implementation Plan

Stages 1, 2 and 3+4 are independent. Stage 3/4 tests use a synthetic `ChartFit`, so they do not
wait for the real fit. Suggested batches: **[1]**, then **[3, 4]** built back to back, with
**[2]** in parallel by investigator plus implementer.

1. **Stage 1 — `dcs-coords` library and migration.**
   1. Create the package and move the code and tests verbatim. Add `mgrs_to_wgs84`, the UTM pair,
      and `arrays.py`.
   2. Migrate world-model, then body-layer, then the run scripts, `fast-tests.sh` and the docs.
      Delete `world-model/src/coordinates/`.
   3. **Done when** `grep -rn "from coordinates\|import coordinates" --include=*.py .` returns
      nothing, world-model's and body-layer's full suites pass unchanged, `dcs-coords`' suite
      passes, `run-body-layer.sh` starts, and the libraries' control-point tests still assert the
      same tolerances.

   No behaviour change anywhere. This is a refactor, so it takes the Refactor sequence; the
   aligners skip it.
2. **Stage 2 — Syria 32m fit, gated.**
   - **2a recon (investigator).**
     - Confirm or refute `Airbase.getRunways()` on 2.9.32, and its fields, against the installed
       `Scripts/` and Hoggit.
     - Find on the 32m chart, by crops at the provisional positions, which of at least 8
       Syria/Turkey airfields print a runway outline and which navaids print a symbol, not only a
       text box (`2026-09-03-m2-rastercharts-recon.md` saw `VOR·DME·NDB ALEPPO` boxes).
     - Write the result to `raster-chart-viewer/research/`.

     If `getRunways` is unavailable, runway acceptance uses ILS axes, judged cross-track only,
     plus navaids and road junctions.
   - **2b grid fit.** `chartfit_solve.py` and `fit_chart.py` `seed/predict/refine/solve`, with
     solver unit tests on synthetic point sets: a known affine recovered to 1e-6; per-sheet
     pieces; a hold-out split that never draws from a single sheet. Report the hold-out residual
     per sheet.
   - **2c DCS-feature check.** `export_chart_control_features.py`, then picking the printed
     features' px from crops, then `accept`. This is the gate (diagram above). **Stop and report
     to the user with the numbers and an SVG of the residual vectors over the chart outline, on
     either outcome**, before 2d or `write`.
   - **2d (only if the gate says "coherent").** A feature-anchored per-sheet fit, re-checked on
     held-out features.
   - **2e** `write` `syria-32m.json` (`confidence="provisional"`) and the research note.
3. **Stage 3 — server API.**
   - `chartfit.py` (load and apply) with tests on a synthetic fit file, including a refusal for
     each way the file can be bad.
   - `sheets.py`, the routes, persistence, bounds and errors.
   - Real-server tests in the `test_server.py` pattern:
     - the full create, marks, publish, poll, bin cycle;
     - the `since` revision;
     - each 4xx below;
     - NaN/Infinity in JSON (Python's `json` accepts `NaN`; it must be rejected as 400, the same
       as a missing number);
     - an atomic batch (one bad mark stores none);
     - a draft never visible to `GET`;
     - persistence across a server restart;
     - `api_point_to_xz` pinned with a real beacon's x/z.
   - `send_test_sheet.py`.
4. **Stage 4 — page.**
   - `drawing.js` HQ marks and text, then `hq-sheets.js`, then `index.html`.
   - Node tests: `mergeSheets` (new at the bottom, visible, not made active (U2); seen not re-added; binned absent);
     `parseStore` round-trips `hq` and `hqSeen` and drops bad marks; the eraser is in `strokes`
     after the marks; Undo leaves the marks.
   - Manual browser check: send with the test script; the sheet slides on in an open tab, is
     there on reload, in a second browser, and after a viewer restart; bin it, then reload, and
     it stays gone.
5. **Stage 5 — acceptance (needs the real fit).**
   - **Desk:** `send_test_sheet.py --fit-check` lays every acceptance feature on the chart, and
     the user judges by eye.
   - **In the sim:** a route sent with `--route` through Mission Editor waypoints placed on
     recognisable features (a bridge, a junction, a runway end) and flown at low level: does each
     circle sit on the feature, within ~100 m? On a pass, `confidence` goes to `"confirmed"`.
     The flight card names `main` (`#needs-flight`).

### Server API (Stage 3) — contract

All bodies are JSON. The caller is MI's **server process**, not a browser, so no CORS. LAN-only,
no auth, the same posture as aircraft-layer and body-layer POSTs.

| Method, path | Body | Success | Errors |
|---|---|---|---|
| `POST /api/v1/terrains/<t>/sheets` | `{"name": str}` | 201 `{sheet_id, state, fit}` | 404 unknown terrain; 409 `terrain_not_fitted`; 400 name; 429 `too_many_drafts`; 429 `too_many_sheets` (published cap reached) |
| `POST /api/v1/sheets/<id>/marks` | `{"marks": [mark…]}` | 200 `{marks_total}` | 404; 409 not a draft; 422 `{mark_index, reason}` |
| `POST /api/v1/sheets/<id>/publish` | — | 200 | 404; 409 not a draft or no marks; 429 `too_many_sheets` |
| `DELETE /api/v1/sheets/<id>` | — | 204 (draft only) | 404; 409 published |
| `GET /api/v1/terrains/<t>/sheets?since=<rev>` | — | 200 `{revision}` or `{revision, sheets:[{id, name, marks_px}]}` | 404 |
| `POST /api/v1/sheets/<id>/bin` | — | 200 (idempotent) | 404 |

Marks: `{"kind": "circle", "at": [x, y], "radius_m", "color", "width_m"?}`,
`{"kind": "polyline", "points": [[x, y]…], "color", "width_m"?}`,
`{"kind": "text", "at": [x, y], "text", "size_m", "color"}`. Sizes are in ground metres, so they
are anchored to the chart like ink (U3). Every point goes through `ChartFit`; the server converts
metres to px with the local scale. The default `width_m` is the pen's own width
(`MARKER_WIDTH_CHART_PX` = 16 px = 512 m at 32 m/px). **Note:** that is wide for a route line; the
caller can pass a narrower one.

**Bounds** (first cuts, from the existing constants where one exists):

| What | Bound |
|---|---|
| Body | 256 KiB |
| Name | 1–40 characters, `LAYER_NAME_MAX` reused, the same trim |
| Text | 1–40 characters, no control characters |
| Marks per sheet | at most 500 |
| Points per polyline | 2–1000 |
| Points per sheet | at most 5000 |
| `radius_m` | 10–50,000 |
| `width_m` | 10–2000 |
| `size_m` | 50–10,000 |
| Colour | `red`/`blue`/`black`, `ALLOWED_COLORS` mirrored in Python |
| Drafts per terrain | at most 10, a draft expires after 1 h |
| Published (not binned) per terrain | at most 50; at the cap, create and publish answer 429 `too_many_sheets` (the player bins old sheets to make room). **Never an auto-evict** of an unbinned sheet (E7; plan check Finding 1) |
| Tombstones kept | at most 500 |

Every number is checked with `math.isfinite` at parse time; NaN and Infinity take the same 400
path as a missing field. **Never a partial draw:** a batch is validated entirely before anything
is stored.

**Fit provenance on every sheet.** The stored sheet keeps the caller's x/y, the fit id and the
fit's `confidence` alongside the derived px. So a later refit can re-derive px from the original
coordinates rather than trusting stale pixels, and the caller is told how good the placement is.

**Constants that would want the tuning mechanism**: the poll interval (5 s), the draft TTL (1 h)
and the bounds above. `body-layer/src/tuning.py` does not exist outside body-layer, so these are
declared as plain module constants with a `#:` comment. **Noted here, not improvised.** None of
them changes what Petrovich does.

### Co-moving Fields

Triggered by step 6a: the server's sheet `state` is written by the caller (create, publish) and
by the page (bin). The page's layer and `hqSeen` move with it.

**Construction sites to grep before building:** `makeLayer(`, `addLayer(`, `parseStore`'s layer
literal and `deleteLayer`'s fresh layer in `drawing.js`. **`parseStore` builds every layer fresh as
`{id, name, visible, strokes}`, so it will silently drop `hq` unless changed.** That is the exact
fresh-construction failure step 6a records. On the server, every `Sheet(` construction, including
load-from-disk.

| Field | Written by | Transition | Must hold true after |
|---|---|---|---|
| `Sheet.state` (server) | caller | create | `draft`; absent from every `GET` |
| `Sheet.state` | caller | publish | `published`; `revision` incremented and persisted before the 200 |
| `Sheet.state` | page | bin | `binned`; never in a later `GET`; `revision` incremented |
| `layer.hq` (page) | `mergeSheets` | arrival | the layer exists at the bottom (U2), visible, `hq.sheetId` set; the active (pen) layer unchanged unless there was none |
| `store.hqSeen` (page) | `mergeSheets` | arrival | contains `sheetId` **in the same save** as the new layer |
| `layer.hq` | `parseStore` | reload | `hq` and its marks carried through; a layer whose `hq` fails to parse keeps its strokes and loses only the bad marks |
| `store.hqSeen` | page bin | bin | still contains `sheetId` (never removed), so a failed bin POST cannot resurrect it in this tab |
| `layer.hq` | rename, reorder, toggle | any | unchanged (`hq` is content, not state) |

### Invariants check

- **DCS is authoritative.** Acceptance is against DCS features at DCS x/z. The chart, a scan of a
  real-world chart, is the thing being fitted, never the authority on positions. The printed
  graticule enters only through the confirmed tmerc.
- **Provenance and uncertainty.** Every control point carries a source, a measurement method and
  `uncertainty_m`. The fit carries `source`, `confidence`, `dcs_version` and its residual report.
  Each sheet carries its fit id and `confidence`.
- **Read-only DCS.** Tiles are decoded in memory from the zip. The probe is mission scripting
  that writes to Saved Games. Nothing is extracted to disk except scratch crops, which are never
  committed.
- **Module independence: a deliberate departure, user-directed.** *"These should be a separate
  small common tools library that any module can import"* (explore notes, round 1). Recorded in
  root `CLAUDE.md` "Subprojects" as the second named exception, beside body-layer <-> world-model.
  It is narrow: pure coordinate math, no state, no I/O.
- **Sane values.** Non-finite input is rejected; every size is bounded; an off-chart point is
  refused, never clamped onto the chart edge.
- **No omniscience (E10).** The viewer draws what it is sent. Filtering author-only knowledge is
  MI's job before it sends ([[MI-1.5]]). Written into the API doc so that a later caller does not
  read the viewer as a filter.
- **`world-model/data/` stays uncommitted.** Junction export reads a local store; only the picked
  control points (numbers) are committed.

### Expectations trace (for plan-aligner)

| Expectation | Where it is met |
|---|---|
| E1 | Stage 2 gate and Stage 5 |
| E2 | The API carries any polyline/circle/text; the route content is MI's ([[MI-B9]]) |
| E3 | Drafts are invisible; the page receives a sheet only once it is published, whole, and it slides on (L9) |
| E4 | Server store, persisted, polled by any tab or device |
| E5 | The sheet is an ordinary layer; the bin is synced |
| E6 | Superseded by the user (a new sheet each send) |
| E7 | Nothing is ever replaced; a cross-device bin does not remove another tab's copy |
| E8 | Every failure is a 4xx to the caller, nothing drawn |
| E9, E10 | The caller's |

### Risks & Unknowns

- **The DCS-vs-chart offset (the gate).** If DCS terrain is locally offset from the printed
  chart by hundreds of metres in varying directions, ~100 m everywhere is not reachable without a
  dense warp. Stage 2 stops and reports rather than building it unasked.
- **Picking printed features by eye is slow and error-prone.** The px of a navaid symbol or a
  runway end is ±1–2 px (32–64 m). Mitigation: crops with the prediction marked; points with
  large residuals are re-picked by a second reader, never silently dropped; the hold-out set is
  never used to tune.
- **Sheet seams.** The 32m tier is 16 separately scanned sheets. A per-sheet fit can step at a
  seam, so a route line across a seam would kink. The solver reports the seam discontinuity; more
  than 50 m is a reason for a continuity constraint.
- **The mosaic's east-edge anomaly** (`2026-12-08` note, spacing shrinking toward x = 32768). It
  may need the valid region pulled in from the edge there. E1 says "edges included", so this is
  reported, not hidden.
- **The migration touches body-layer's run command.** A forgotten `PYTHONPATH` fails at startup,
  loudly. The launcher's scripts are in `run-scripts/`, and all four are listed.
- **`getRunways` is unverified** (2a). The plan does not depend on it; it only improves the
  acceptance set.
- **The 512 m default line width** may be too wide for a route; it is the caller's to set.
- **Redraw cost** ([[RC-B4]]): HQ marks add to the per-frame redraw. 5000 points is in the same
  range as a busy hand drawing; monitor, no change planned.
- **Second-order effect:** the library unblocks MI computing MGRS locally instead of a
  world-model round trip ([[MI-B8]]-shaped work; performance memory
  `project_mi8_mgrs_double_fetch.md`). The API is the delivery path for every later HQ sheet
  (friendly flights, enemy positions), so its mark vocabulary is the long-lived part. The fit
  file format sets the pattern for Caucasus, Afghanistan and Kola ([[RC-B5]]–[[RC-B7]]).

### User decisions (2026-12-10, on the design review page)

The user's answers to U1-U6, verbatim, then *"approved, go ahead"*:

- **U1 — "which ever is easier to implement".** Read: the grid fit alone (2b) is built; the
  feature-anchored correction (2d) is built **only if the 2c gate fails with a coherent offset**,
  since then it is the easier way to pass U6 (DCS features join the same least-squares solve).
  An irregular offset still stops and goes to the user.
- **U2 — "to bottom".** An arriving HQ sheet goes to the **bottom** of the layer stack, visible,
  sliding on; it does not become the pen's layer (the player's pen stays on his own top sheet).
  Supersedes the recommendation below and every "on top" in this plan.
- **U3 — "yes"**: sizes in ground metres only.
- **U4 — "yes"**: binning stops delivery only; other open tabs keep their copy and ink.
- **U5 — "yes"**: `dcs-coords/`, package `dcs_coords`, no `ROADMAP/` of its own.
- **U6 — "approved"**: median <= 100 m, every check point <= 200 m, >= 12 DCS features on >= 4
  sheets, edges included.

### Gate run 1 and the re-measurement (2026-12-10)

Gate run 1 (`stage2-gate-report.md`) FAILED at median 5 km, but on a 7-point global affine whose
own held-out grid point missed by 3 km -- the fit, not the DCS-vs-chart question, failed. Main
loop proposed measuring each check feature against the printed UTM 10 km grid square it sits in
(local fit from the square's printed crossings). User, verbatim:

> *"ignore the airfield positions, since they are not relieable. earlier finding was that navaid
> position was (much more) reliable, use them. Ok for grid-square method."*

- **U7 — check features are navaids only** (VOR, NDB, TACAN, DME symbols as printed), matched to
  their `beacons.lua` entries. Airfield discs / ARPs / ILS-pair runway midpoints are not used for
  the gate. The U6 bar (median <= 100 m, every point <= 200 m, >= 12 features on >= 4 sheets)
  applies to navaids.
- **U8 — grid-square method**: chart px -> DCS x/z by a local fit inside the printed 10 km UTM
  square (its crossings' UTM -> lat/lon -> DCS x/z via `dcs_coords`, forced zone). The full fit
  (2e) becomes the same method over the whole chart if the gate passes.

**Gate run 2 (`stage2-gate-report-run2.md`) INCONCLUSIVE; main-loop check of Aleppo:** the teal
UTM/MGRS grid on the 32m chart is printed as **100 km lines only** (crossing labelled with the four
100 km square IDs, e.g. BA/CA/BV/CV), with the 10 km positions as **short ticks along those
lines** -- there are no 10 km squares to take corners from, which is why run 2's corners were off
by 1-2 km. (`2026-12-08-chart-scale-mgrs.md`'s "full 10 km line network" does not hold here.)
U8 is applied as: the "grid square" is the printed **100 km square** containing the navaid; its
control points are the 100 km crossings and the 10 km ticks along its edge lines (plus black
graticule crossings/minute ticks inside it where clear); a low-order polynomial fit per square,
validated on held-out ticks before any navaid is compared.

**UTM zone boundaries (2026-12-10).** The user noticed on the Syria chart that MGRS `Y*` and `B*`
squares are not 100 km wide: they are cut at the zone 36/37 edge, 36°E (zone 36 ends at
E≈783 km at 32°N .. 765 km at 37.5°N; zone 37 starts at E≈217 .. 235 km), and the two grids meet
at ~2-3°. User: *"Have the alignment work take this into account."* So every fit (Syria and the
later [[RC-B5]]-[[RC-B7]]) reads each side's printed grid in its own zone (forced-zone UTM), never
assumes a 100 km square or one grid direction across a zone edge, and keeps at least one gate
navaid away from the edge in each zone. Zone edges: Syria 36°E (maybe 42°E at the far east),
Caucasus 42°E, Afghanistan 66°E, Kola 24°E / 30°E / 36°E.

**Gate run 3 (`stage2-gate-report-run3.md`) INCONCLUSIVE:** the one 100 km square built (Gaziantep,
zone 37 "C" column) failed its own held-out tick check (median 410 m, max 5.5 km): automated
picks carry ~10-15 px errors, and a fit per small patch from a few points passes them straight
through. Main loop proposed fitting the **chart's own projection** globally instead.
**U9 (user, 2026-12-10: "good idea, do it"):** model the 32m chart as a map projection (first
hypothesis: Lambert conformal conic, the usual for these aeronautical series; to be confirmed or
rejected by residuals) plus a small affine for print/scan placement, fitted once to hundreds of
graticule crossings and 10 km grid ticks over the whole mosaic so that picking noise averages
out; robust fitting rejects bad picks. Chart px -> projection -> lat/lon -> DCS x/z
(`dcs_coords`, exact). The 2c gate (U6, U7 navaids) then runs against this model. Fallback, if
the model cannot reach a sane held-out residual: a user click-calibration mode in the viewer.

**Gate run 4 (`stage2-gate-run4-progress.md`): U9 fails.** The 32m mosaic is stitched from
separately placed paper sheets (~2° of latitude; seams on graticule lines, jogs up to 46 px
≈ 1.5 km); one projection + one affine reaches only 286 m held-out median (TM, best). Line
localisation itself is precise (per-band fits 18-37 m); the failure is the sheet structure.
**U10 (user, 2026-12-11: "option 2"):** the click-calibration fallback -- the user clicks the
control points in the viewer. Consequence found while scoping it: the fit has to be **per paper
sheet**, so clicks scale with sheets (a few per sheet), not 15-20 for the whole map as first
estimated.
**U11 (user, 2026-12-11), answering how to shape it:** *"1 - eventually whole map. 2 - I do not
know where sheet borders are, the borders would have to be drawn on the map to make them visible.
That is appectable temporary solution for this. 100+ clicks is something I'd rather avoid. I'd
rather do combintation of my clicking and then automated alignment."* So: a hybrid -- the user
supplies a few clicks, automation does the per-sheet alignment; sheet borders are drawn on the
map (temporary is acceptable); whole-map coverage is the eventual goal; well under 100 clicks.

### Decisions Requiring User Input

- **U1: If DCS features sit visibly off their printed counterparts, where does a circle go?**
  Over the printed feature, so that the circle lands on the bridge the chart shows (2d,
  feature-anchored). Or at the true position of the DCS point, so that the circle may sit beside
  the printed bridge. — recommend: **over the printed feature**; why: the pilot compares the chart
  with what he sees out of the window in DCS, and a feature-anchored fit makes those agree.
  Only asked for real if the gate says "coherent offset".
- **U2: Where does an arriving HQ sheet go in the layer stack?** — recommend: **on top**, like
  any new layer (L7/L19), which makes it the layer the pen draws on next (L4); why: "ordinary
  layer" behaviour, and the sheet slides on visibly, so the change of active layer is seen. The
  alternative (just under the top-most player layer) keeps his pen on his own sheet but makes
  arrival less visible.
- **U3: Circle, line and text sizes in ground metres only (chart-anchored, like ink), no
  screen-pixel option?** — recommend: **metres only**; why: the film analogy, and a screen-sized
  label would not behave like anything else on the chart. A later caller can still pick large
  sizes.
- **U4: Binning on one device: stop delivery only (other open tabs keep their copy and ink), or
  also remove it from every open tab?** — recommend: **stop delivery only**; why: removing it
  from another tab could take the player's ink on it with it (E7), and binning on two screens is
  rare.
- **U5: Library name and home: `dcs-coords/` (package `dcs_coords`) at the repo root, with no
  `ROADMAP/` of its own (like `launcher`)?** — recommend: **yes**; why: a small library with no
  milestones; a roadmap directory would sit empty.
- **U6: The acceptance bar for "~100 m".** — recommend: **median at most 100 m and every check
  point at most 200 m**, over at least 12 DCS features on at least 4 sheets, edges included; why:
  "~100 m" read as typical error, with a ceiling so that no single waypoint is badly off.
