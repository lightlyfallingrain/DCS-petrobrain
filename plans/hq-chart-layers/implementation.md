### Implementation Summary

Stage 1 of `plans/hq-chart-layers/plan.md`: moved `world-model/src/coordinates/` verbatim into a
new standalone library `dcs-coords/` (package `dcs_coords`), added `mgrs_to_wgs84` and the
forced-zone UTM pair, split the numpy-dependent array helper into its own `dcs_coords.arrays`
module, migrated every caller in world-model and body-layer, and updated run scripts, docs and
`.claude/scripts/fast-tests.sh`. Pure refactor — no behaviour change, per the plan.

### Files Changed

- `dcs-coords/` — **new subproject.** `pyproject.toml` (dependency `pyproj>=3.6`, optional group
  `arrays` for numpy), `CLAUDE.md`, `README.md`, `.gitignore` (added — world-model/launcher
  pattern; without it a symlink-less `.venv` showed as untracked because `.venv/` as a gitignore
  pattern does not match a symlinked directory the same way it matches a real one).
  - `src/dcs_coords/__init__.py` — moved from `world-model/src/coordinates/__init__.py`;
    `dcs_to_wgs84_array` removed to `arrays.py` so this module needs only `pyproj`.
  - `src/dcs_coords/projections.py` — moved verbatim.
  - `src/dcs_coords/mgrs.py` — moved, `wgs84_to_mgrs` unchanged; added `mgrs_to_wgs84` (parses
    zone/band/100km-square/digits, resolves the northing's 2,000 km cycle ambiguity from the
    band's approximate latitude), `wgs84_to_utm`/`utm_to_wgs84` (forced-zone pair for the Syria
    36/37 boundary).
  - `src/dcs_coords/arrays.py` — new; `dcs_to_wgs84_array`, the one numpy-dependent module.
  - `tests/test_coordinates.py`, `tests/test_mgrs.py` — moved, plus new round-trip/edge-case tests
    for the added functions (see "Notable Discoveries" for what stayed in world-model instead).
- **world-model**: `src/coordinates/` deleted (no shim). Every import site (`src/api/server.py`,
  `src/build/{ingest_osm,ingest_probe,ingest_srtm,ingest_terrain,ingest_towns,region,validate}.py`,
  `src/query/describe.py`, `src/terrain/resample.py`, 24 `tools/*.py` scripts, all affected
  `tests/*.py`) now imports `dcs_coords`/`dcs_coords.arrays`/`dcs_coords.projections`/
  `dcs_coords.mgrs`. Every `tools/*.py` script with the existing
  `sys.path.insert(0, str(_WORLD_MODEL_ROOT / "src"))` pattern gained a second line adding
  `../dcs-coords/src`. `pyproject.toml` (`mypy_path`, `pythonpath`, `known-first-party`: `coordinates`
  → `dcs_coords`), `CLAUDE.md` ("Tech stack" coordinate-transforms entry), `RUN.md` (two lines),
  `docs/M9_OSM_RUN_INSTRUCTIONS.md`, `src/raster/registration.py` and `src/dcs_data/beacons.py`
  (docstring dotted-path references only).
- **body-layer**: `src/body.py`, `src/mission_memory/{admission,marks}.py`,
  `src/perception/association.py` — imports. `src/belief/mission_phase.py`,
  `src/perception/light_level.py` — docstring dotted-path references, reworded off
  "world-model's `dcs_coords...`" since the library is no longer world-model's own.
  `pyproject.toml` (`mypy_path`, `pythonpath`, `known-first-party`; dependency comments rewritten —
  see Notable Discoveries on the numpy finding), `CLAUDE.md`, `RUN.md`, `ROADMAP/BL-17.md`,
  `docs/STRUCTURE.md` (docstring/doc dotted-path references). `tools/check_rules.py` — functional
  `sys.path.insert` gained the third entry. `tools/{dbg,flight_test,measure_gate_calibration,
  measure_same_group_fold,speak_samples,voice_repl}.py` — usage-doc `PYTHONPATH=` examples.
  `tests/{test_association,test_body,test_mark_fn_theatre,test_mission_memory_admission,
  test_mission_memory_marks,test_mock_flight_chain}.py`, `tests/support/mock_flight_scenario.py` —
  imports/docstrings. `tests/test_tuning.py` (4 occurrences) and `tests/test_optic_policy.py` (1) —
  **functional fix**: these build a from-scratch subprocess `env` dict with an explicit
  `PYTHONPATH`; each gained a `dcs_coords_src` entry (see Notable Discoveries — this was not on
  the plan's test list).
- **root**: `CLAUDE.md` "Subprojects" — recorded `dcs-coords/` as the second named in-process-import
  exception beside body-layer ↔ world-model.
- **run-scripts**: `run-body-layer.sh`, `run-body-layer-debug-view.sh`, `run-world-model-api.sh` —
  `PYTHONPATH` gained `../dcs-coords/src`. `run-world-build.sh` — unchanged; it sets no
  `PYTHONPATH` itself (`build_world_model.py`'s own `sys.path.insert` covers it).
- `.claude/scripts/fast-tests.sh` — `PP` now also covers `world-model` (`src:../dcs-coords/src`),
  not only the pre-existing `body-layer` special case.

### A local, reversible decision not fully spelled out by the plan

The plan said `test_coordinates.py`/`test_mgrs.py` "move from world-model, with their control
points." In practice only **one** test in each file depends on something world-model-owned:
`test_control_point_within_expected_residual` (world-model's `tests/control_points.py`'s
`CONTROL_POINTS`, itself consumed by five *other* world-model tests — not something that could
move to dcs-coords without a cross-subproject test-to-test import) and
`test_describe_position_carries_mgrs` (`query.describe`/`store.writer`). Every other test in both
files is pure library behaviour (round-trip, unknown theatre, beacon self-consistency, live
`coord.LOtoLL` points, MGRS grid references) with no world-model dependency at all — contrary to
what "with their control points" might suggest, the three beacon/live-point test tables
(`PROVISIONAL_BEACON_POINTS`, `AFGHANISTAN_LIVE_POINTS`) are inline literals in the test file
itself, not control-point-fixture-dependent. So: those two single tests stay in
`world-model/tests/{test_coordinates,test_mgrs}.py` (same filenames, now much shorter, each with a
docstring explaining the split); everything else moved to `dcs-coords/tests/`.

### Tests Added

- `dcs-coords/tests/test_mgrs.py::test_mgrs_round_trip` — `wgs84_to_mgrs` → `mgrs_to_wgs84` within
  2e-5 deg at every theatre's tmerc origin, the 36/37 zone boundary, Syria's band S/T boundary, and
  Kola's Norway zone-32 exception.
- `::test_mgrs_to_wgs84_malformed_raises` — empty string, garbage, bad zone/band, mismatched
  easting/northing digit counts.
- `::test_utm_round_trip_forced_zone` — `wgs84_to_utm(..., zone=36)` vs `zone=37` for the same
  point near the Syria chart's zone boundary give different eastings, and each round-trips through
  `utm_to_wgs84` with the same forced zone.
- `::test_utm_default_zone_matches_natural_zone` — omitting `zone` matches the natural zone for a
  point not near a boundary.

### Checks

**dcs-coords/** (new `.venv`, created in this worktree — see below):
- ruff format --check: pass
- ruff check: pass
- mypy src (strict): pass (4 source files)
- mypy tests: pass (2 source files)
- pytest tests -q: pass (35 passed)

**world-model/** (checked against the worktree's own source, using the main checkout's `.venv`
binaries by absolute path per `[[worktree-venv-borrow-also-applies-to-implementer]]` — no venv
exists in a fresh worktree, and this one's dependencies did not change):
- ruff format --check (src, tests): pass (122 files)
- ruff check (src, tests): pass (one auto-fixed `I001` in the new `test_coordinates.py`, then
  clean)
- mypy src (strict, `cd world-model && mypy src`): pass (72 source files)
- mypy tests: 119 pre-existing errors — confirmed identical count against the unmodified main
  checkout (`cd world-model && .venv/bin/mypy tests`); not the canonical command
  (`CLAUDE.md` "Commands" names `mypy src` only) and not a regression
- pytest tests -q: 617 passed, 3 skipped

**body-layer/** (same borrowing approach):
- ruff format --check (src, tests, tools): pass (266 files)
- ruff check (src, tests, tools): pass
- mypy src (strict): pass (102 source files)
- mypy tests: 391 pre-existing errors — confirmed identical count against the unmodified main
  checkout; not the canonical command, not a regression
- pytest tests -q -m "not slow": pass (4029 passed, 27 deselected, 4 xfailed) — first run failed 5
  tests with `ModuleNotFoundError: No module named 'lupa'` because the main checkout's own
  `body-layer/.venv` never had `lupa` installed despite it being declared in `pyproject.toml`
  since BL-17 (an environment gap, not something this change caused); installed it
  (`pip install lupa==2.8`, the exact pin) into that shared venv and the suite passed clean. Then
  found 5 more failures from `test_tuning.py`/`test_optic_policy.py`'s own from-scratch subprocess
  `PYTHONPATH` (see above) — fixed, reran, all green.

**`.claude/scripts/fast-tests.sh <subproject>`**: could not run as the implementer normally would
in this worktree. Its `$SUB/.venv/bin/pytest` lookup needs a real venv at that path; a fresh
worktree has none (gitignored), and this WSL clone's borrowed-venv binaries have a broken shebang
when invoked directly (confirmed pre-existing: `cd /home/sg/Code/DCS-petrobrain && .claude/scripts/
fast-tests.sh world-model` fails identically on the **unmodified main checkout**, same "required
file not found" on `.venv/bin/pytest` — the documented "WSL venv broken shebangs" environment
note, `.venv/bin/python -m <tool>` is the workaround `fast-tests.sh` itself does not use).
Symlinked `world-model/.venv`/`body-layer/.venv` to the main checkout's venvs long enough to run
`fast-tests.sh dcs-coords` (passed, 35/35) and confirm the same pre-existing failure for the other
two, then removed both symlinks before finishing (plain `.venv` is gitignored on trailing-slash
match, but a *symlinked* `.venv` is not — `git check-ignore` confirmed the mismatch — so leaving
them would have shown as untracked). Ran the equivalent checks manually instead (ruff/mypy/pytest
above), which is the substance `fast-tests.sh` would have run.

**`dcs-coords/.venv`**: created fresh with `python3 -m venv dcs-coords/.venv` +
`pip install -e "dcs-coords[arrays]" pytest ruff mypy numpy` (network access worked in this
sandbox). No borrowing needed since the main checkout never had one (new subproject).

### Notable Discoveries

- **Splitting `dcs_to_wgs84_array` out of `dcs_coords/__init__.py` removes body-layer's numpy
  dependency, not just slims the chart-fit tool's.** Measured with an isolated pyproj-only venv
  (no numpy) importing `dcs_coords`, `query.describe`, `store.reader`, `query.line_of_sight` — all
  four import clean, and `grep` confirms body-layer's own `src`/`tests` never import numpy
  directly. The `numpy>=1.26,<2.5` dependency in `body-layer/pyproject.toml` (added 2026-10-02
  because the *old*, unsplit `coordinates/__init__.py` pulled numpy in unconditionally) is now
  dead weight — kept declared rather than removed, since Stage 1 is scoped as a no-behaviour-change
  refactor and dependency removal is a separate decision; comment rewritten to say this plainly
  rather than repeat the now-false "`perception.association` imports `coordinates`, which needs
  numpy" claim. Flagging for a follow-up pass if the project wants the dependency actually dropped.
- **`test_tuning.py`/`test_optic_policy.py` build their own subprocess `PYTHONPATH` from scratch**
  (not inherited, not through `fast-tests.sh`'s `PP`) — exactly the "test the plan's test-impact
  list as hypothesis" case the role brief warns about. The plan's Stage 1 "Done when" criterion
  ("world-model's and body-layer's full suites pass unchanged") caught this the first time the
  full suite actually ran, not from reading the plan or `grep`ping for `coordinates` imports (these
  five tests use `sys.executable`/`importlib`, so they don't show up in an import-statement grep at
  all — only running them surfaces the gap). Fixed; see Files Changed.
- **The main checkout's `body-layer/.venv` was missing `lupa`** despite it being a declared,
  pinned dependency since BL-17 — unrelated to this change, caught only because running the full
  suite (rather than a subset) hit the 15 collection errors it causes. Installed the exact pinned
  version into that shared venv; worth a note for whoever next borrows that venv and wonders why
  rule-sandbox tests were silently absent from a `-k`-filtered run.
- **A gitignored `.venv/` pattern does not match a *symlinked* directory** in this git version —
  `git check-ignore -v` confirmed a `world-model/.venv` symlink (pointing at the main checkout's
  real venv) shows as untracked, not ignored, even though a real `.venv` directory there would be.
  Relevant to anyone tempted to symlink-borrow a venv into a worktree rather than invoking the
  borrowed binary by absolute path with cwd in the worktree (the documented pattern,
  `[[worktree-without-venv-borrow-tooling]]`) — the symlink has to come back out before the
  worktree's `git status` is clean.

### Memory

Saved `.claude/agent-memory/implementer/feedback_fast_tests_sh_broken_shebang_wsl.md` (the
environment limitation above) and
`.claude/agent-memory/implementer/project_dcs_coords_split_removes_bodylayer_numpy_dep.md` (the
numpy finding), both staged with the rest of this commit.

---

### Implementation Summary — Stage 3+4

Stages 3 and 4 of `plans/hq-chart-layers/plan.md`: the server-side sheet store and REST API
(Stage 3), and the page-side HQ marks/pickup/bin (Stage 4). Stage 2 (the real Syria 32m fit) is out
of scope and not built — every test here uses a synthetic `ChartFit`, and the server answers
`409 terrain_not_fitted` when no fit file exists for a terrain/tier, per the plan.

### Files Changed

**Stage 3 (server), committed separately as `9180eb1a`** — see that commit for its own file list
(`chartfit.py`, `sheets.py` new; `server.py`, `__main__.py`, `.gitignore` modified;
`test_chartfit.py`, `test_sheets.py` new; `test_server.py` extended). Not repeated here.

**Stage 4 (page) and the stand-in tool, this entry:**

- `raster-chart-viewer/tools/send_test_sheet.py` — new. Mission-Interpreter stand-in, stdlib
  `urllib.request` only. `--route POINTS.json`: numbered `WP0..WPn` circle+text marks plus one
  polyline, from a JSON list of `[x, y]`. `--fit-check`: one circle+label per `role=="acceptance"`
  record in `fits/<terrain>-<tier>.points.json` — refuses cleanly with no traceback while that file
  does not exist (Stage 2 has not written one yet), rather than crashing. Not covered by this
  subproject's own canonical `ruff`/`mypy` invocation (`CLAUDE.md` "Commands" names `src`/`tests`
  only, and `world-model/tools/` is explicitly excluded from *its* canonical commands the same
  way) — checked anyway (`ruff format`/`check`, `mypy --strict`, a live smoke test against a real
  server instance on a throwaway port) as a matter of course, not because required.
- `raster-chart-viewer/static/drawing.js` — a layer gains `hq: null | {sheetId, marks}`
  (`makeLayer`'s third, optional parameter); `createStore`/`parseStore` gain a store-level
  `hqSeen: []`. New pure functions `parseOneHqMark`/`parseHqMarks`/`parseHqField`, exported, used
  by `parseStore` to re-validate a layer's `hq` on a sessionStorage round-trip with the same
  defensive posture (colour allow-list, finite numbers/points, bounds) `parseStrokeList` already
  has for ordinary strokes. `drawLayer`'s new `drawHqMarks(targetCtx, layer)` paints a layer's
  `hq.marks` *before* its `strokes`, in **both** branches (plain and eraser-composited) — so an
  eraser stroke (destination-out) erases HQ ink like any ink, and Undo/Clear (strokes only) never
  touch it. `listLayers` gained `hqSheetId` (the sheet id, or `null`) so the page's bin handler can
  tell an HQ layer apart without reaching into the store. Three new, narrow `createController`
  methods for `hq-sheets.js`'s own merge to go through rather than touching the store
  directly: `hqMergeTarget()` (the live store, or `null` while disabled), `finishHqMerge(ids)`
  (starts the L9 slide-on roll for each, then persists and redraws once), `hasActiveStroke()` (so
  a merge can defer while mid-draw).
- `raster-chart-viewer/static/hq-sheets.js` — new. Pure core: `parseServerSheets`/`mergeSheets`,
  with its own duplicated copy of the mark-validation rules (see its module comment for why —
  matches `chart-tools.js`'s existing precedent of duplicating `drawing.js`'s small pure helpers
  rather than requiring cross-module in the browser, so each file's `node --test` suite stays
  independent). `mergeSheets(store, serverSheets)` inserts each not-yet-seen sheet as a new layer
  at **index 0** (U2: the bottom of L6's paint order), visible, recorded in `hqSeen`, never made
  active. DOM wiring: `createController({drawingController, baseUrl})` polls
  `GET /api/v1/terrains/<terrain>/sheets?since=<rev>` every 5 s while the open tier is `32m`,
  deferring a merge (never advancing `since`) while `drawingController.hasActiveStroke()`.
- `raster-chart-viewer/static/index.html` — loads `hq-sheets.js`; builds
  `hqSheetsController = PetrobrainHqSheets.createController({drawingController})`; calls its
  `onTierOpened` alongside every other controller's in `openTier`. `startLayerDrag` gained a
  `hqSheetId` parameter (threaded from `layer.hqSheetId`); the drag-to-trash `onUp` handler fires
  `POST /api/v1/sheets/<id>/bin` (fire-and-forget) when the binned layer had one.
- `raster-chart-viewer/tests/js/hq-sheets.test.mjs` — new, 13 tests.
- `raster-chart-viewer/tests/js/drawing.test.mjs` — 9 new tests (see below); one existing test
  (`listLayers` summary shape) updated for the new `hqSheetId` field, a direct consequence of that
  field's own requirement (same precedent this file's own module comment already documents for the
  U24 store-shape rewrite) — no other existing test needed changing.
- `raster-chart-viewer/CLAUDE.md` — new "API" section (an index into the plan's own contract
  table, not a restatement); "What this is" now names the runtime/tool import-boundary explicitly;
  Structure gained `sheets.py`/`chartfit.py`/`hq-sheets.js`/`tools/`; Testing gained the synthetic-
  `ChartFit` note and the real-beacon pin.

### A real bug found and fixed by the round-trip test itself

`parseOneHqMark` (both copies) first stored a mark's size fields renamed to camelCase
(`radiusPx`/`widthPx`/`sizePx`), but `serializeStore` is a plain `JSON.stringify(store)` with no
matching rename on the way out, and the *same* `parseOneHqMark` is what re-parses a sessionStorage
value on reload — which only ever looks for the server's own snake_case field names
(`radius_px`/`width_px`/`size_px`). Reloading the page would have silently dropped every HQ mark's
size, since the stored JSON's keys never matched what the parser was looking for. Caught by
`test("parseStore round-trips a layer's hq ...")` going red for the right reason (0 marks instead
of 1) on the first run — fixed by dropping the rename entirely and keeping the wire's own
snake_case names end to end in both `drawing.js` and `hq-sheets.js`. The server's own
`sheets.py::StoredMark.to_wire()` already emits snake_case, so no Python change was needed; this
was purely a JS-internal mismatch between two halves of the same module that happened to agree by
accident until a full round-trip was actually tested.

### Design choices not fully spelled out by the plan

- **`listLayers` gained a field (`hqSheetId`) the plan did not name.** The plan's bin requirement
  ("the layer bar's bin action must call `POST .../sheets/<id>/bin` when the binned layer has
  `hq`") needs some way for `index.html` to know that without reaching into the store (which
  `listLayers`'s own existing comment explicitly forbids — "never the layers themselves, so a
  caller cannot mutate strokes by holding this"). Extending the read-only summary was the smallest
  change that respects that existing invariant.
- **The store-mutation door is three narrow methods, not one.** `mergeSheets`'s own signature
  (`(store, serverList)`) is the plan's; to keep it a pure function with no reach into
  `drawing.js`'s private `state`/`redraw`/`saveStrokes`/`startRoll`, `hq-sheets.js`'s DOM wiring
  calls `hqMergeTarget()` to get the store, runs the pure merge itself, then `finishHqMerge(ids)`
  to persist/redraw/roll — rather than one `mergeHqSheets(serverSheets)` method on
  `drawingController` that would have had to reach back into `hq-sheets.js` to find the pure
  function (a reverse, load-order-sensitive dependency the other direction).
- **Poll interval (5000 ms) is a plain literal, not tuned.** This subproject has no tuning
  mechanism (root `CLAUDE.md` "Behaviour-affecting constants" — the loader is body-layer-only);
  noted in `hq-sheets.js`'s own comment as a first cut, by eye, since an HQ sheet reaching a
  cockpit is not time-critical the way a pointer gesture is.

### Tests Added

- `tests/js/hq-sheets.test.mjs` (13): `parseServerSheets` drops a sheet with no id, keeps a
  sheet's good marks while dropping only its bad ones, never throws on non-array input, parses all
  three mark kinds, drops a NaN/Infinity mark field; `mergeSheets` inserts at index 0/visible/not
  active (U2), carries marks and an empty strokes list, never re-adds an already-seen sheet id
  (U4), mints collision-free ids across repeated merges, handles several sheets in one batch,
  tolerates a store with no `hqSeen` yet, never throws on a malformed store/serverSheets, and a
  sheet with zero valid marks still gets a (empty) layer.
- `tests/js/drawing.test.mjs` (9 new, 1 updated): `createStore` starts with `hqSeen: []`;
  `makeLayer` defaults `hq` to `null` and keeps an explicit one; `parseStore` round-trips `hq`/
  `hqSeen` through `serializeStore` (the test that caught the bug above); drops a malformed `hq`
  (no `sheetId`) to `null` while keeping the layer's strokes; drops only the bad marks within an
  otherwise-valid `hq`; the legacy bare-array migration also produces `hqSeen: []`; `listLayers`
  reports `hqSheetId` for an HQ layer and `null` for an ordinary one (updated); `undoStroke`/
  `clearStrokes` never touch a layer's `hq.marks`; an eraser stroke on an HQ layer lands in
  `strokes`, never touching `hq.marks` (the pure-core half of "the eraser is in strokes after the
  marks" — the actual canvas paint-order is `drawLayer`'s DOM-gated half, confirmed by reading the
  code and by the manual browser check below, consistent with this subproject's existing
  convention of not unit-testing canvas draw order, `CLAUDE.md` "Testing").

### Checks

**raster-chart-viewer/** (no `.venv` in this fresh worktree — gitignored, as Stage 1 found for its
own subprojects; used the main checkout's venv by absolute path, same borrowing pattern):
- `ruff format --check src tests tools`: pass (one file auto-formatted during development, clean
  on the final run)
- `ruff check src tests tools`: pass (one `F401` unused import and one `no-any-return` fixed in
  `send_test_sheet.py` during development)
- `mypy --strict src` (run from inside the subproject): pass, 11 source files
- `mypy --strict tools` (not canonical, checked anyway): pass, 1 source file
- `pytest tests -q`: pass, 133 passed (unchanged from Stage 3 — no Python files touched this
  round)
- `node --test tests/js/*.test.mjs`: pass, **258 passed** (236 baseline + 13 new + 9 new,
  1 existing test updated for the new field)
- `node --check` on `drawing.js`, `hq-sheets.js`, and `index.html`'s extracted inline script: pass
- `.claude/scripts/fast-tests.sh raster-chart-viewer`: fails cleanly at the smoke step (`no pytest
  for raster-chart-viewer (expected raster-chart-viewer/.venv/bin/pytest)`) — no venv exists in
  this fresh worktree; ran the equivalent checks manually above, the same workaround Stage 1 used
  (`[[fast-tests-sh-broken-shebang-wsl]]` — a related but distinct failure mode: that memory is
  about a *borrowed* venv's shebang not resolving, this is about no venv existing at all).
- Live smoke test: started a real `RasterChartViewerServer` instance (synthetic fit, throwaway
  port) and ran `send_test_sheet.py --route` against it end to end (draft -> 7 marks added ->
  published) and `--fit-check` against a terrain with no points file yet (clean refusal, exit 1,
  no traceback) — both as expected.

### Notable Discoveries

- See "A real bug found and fixed by the round-trip test itself" above — the most significant
  finding this round.
- `tools/` is explicitly outside every subproject's own canonical check commands (confirmed by
  reading both this subproject's and `world-model/CLAUDE.md`'s "Commands"/"Structure" sections,
  not assumed): a one-off desk script, not part of the pipeline. Checked `send_test_sheet.py`
  anyway as good practice; flagging the convention here so a future check of a `tools/` script in
  any subproject does not get treated as a required-and-failing gate.
- One process note worth keeping for next time: the port this subproject's `CLAUDE.md`
  documents (7801) was already bound by the user's own live viewer instance while this smoke test
  ran — found via `ss -ltnp` before assuming a leftover test process, left it running untouched,
  and used a throwaway port (17801) for the smoke test instead.

### Required Fix 1 (`review-stage3-4.md`) — reload-time recompute/fallback test coverage

- `tests/test_sheets.py` — added `_fit_with_piece` (a `ChartFit` factory parameterised on one
  `AffinePiece`, for building a second fit distinct from `_fit()`'s identity-scale one) and two
  tests exercising `_mark_from_disk`'s `recompute_point`/`recompute_size` branch (sheets.py lines
  ~689-802), which every prior reload test (`test_persistence_across_restart` included) reloaded
  under the *same* fit object and so never exercised:
  - `test_reload_off_chart_under_new_fit_falls_back_to_stored_px` — publishes a circle at DCS
    (100.0, 200.0) under the identity fit, then reloads the same state file under a fit whose
    single piece's valid region (x/z in [1000, 2000]) excludes that point. Asserts the sheet
    survives and its mark's `at`/`radius_px`/`width_px` are exactly the originally-stored values
    (`[100.0, 200.0]`, `500.0`, `DEFAULT_WIDTH_M`) — the fallback branch, not a dropped mark.
  - `test_reload_on_chart_under_new_fit_recomputes_px` — same published sheet, reloaded under a
    fit whose piece still covers (100.0, 200.0) but at double the scale (`a=e=2.0`). Asserts `at`
    is recomputed to `[200.0, 400.0]` (not the stale `[100.0, 200.0]`), `radius_px` to `1000.0`,
    and `width_px` to `DEFAULT_WIDTH_M * 2.0` — the recompute branch.
  - Counterfactual run (per `[[reproduce-thread-safety-claims]]`-style verification, not just
    reading the code): temporarily made `recompute_point` always return the fallback px,
    unconditionally (skipping `self._fit.xz_to_px` entirely). The recompute test went red for the
    expected reason (`[100.0, 200.0] != [200.0, 400.0]`); the fallback test still passed, as
    expected since it asserts the fallback value anyway. Restored the file and confirmed the
    `shasum` of `src/raster_chart_viewer/sheets.py` matched before and after
    (`60bfd1bb6b16db3fb112316f99c708b7a0ff6c3a`).
  - No production code changed — the review's own hand-verification (and this counterfactual)
    confirmed the logic is already correct; this closes the coverage gap only, as the review
    asked.
- Checks (same borrowed-venv pattern as above, no `.venv` in this fresh worktree): `ruff format
  --check src tests tools` pass, `ruff check src tests tools` pass, `mypy --strict src` (from
  inside the subproject) pass (11 files), `pytest tests -q` **135 passed** (133 baseline + 2 new).
  `.claude/scripts/fast-tests.sh raster-chart-viewer` fails cleanly at the smoke step (no venv in
  this fresh worktree, same documented gap) — ran the full subproject suite manually instead,
  which exceeds fast-tests' own scope.
