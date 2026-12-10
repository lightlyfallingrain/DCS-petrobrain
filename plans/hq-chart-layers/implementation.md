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
