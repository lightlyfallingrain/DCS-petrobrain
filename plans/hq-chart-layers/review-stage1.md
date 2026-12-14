### Review Summary

Reviewed Stage 1 of `plans/hq-chart-layers/plan.md` (DCS World video game add-on) — the shared
coordinate library `dcs-coords/` (package `dcs_coords`), world-model and body-layer migrated,
`world-model/src/coordinates/` deleted with no shim. Commits `480860fd..45c42539`, five commits
on top of base `73a526fd` (the plan's own base), matching the task's exact range.

**Pre-step**: HEAD (`e76afb3e`) was a strict ancestor of the stated tip (`45c42539`) with a clean
tree, so `git merge --ff-only 45c42539` was done as instructed, then this review proceeded against
the merged worktree.

**Full read**, not spot-checked: plan.md (Stage 1 section, Affected Files, Implementation Plan,
root CLAUDE.md Subprojects section), implementation.md in full, every commit's diff in the stage
range, the new `dcs_coords` package in full (`__init__.py`, `projections.py`, `mgrs.py`,
`arrays.py`), both migrated `pyproject.toml`s, `fast-tests.sh`, `subprojects.sh`, every run script,
`dcs-coords/CLAUDE.md`, `body-layer/CLAUDE.md`, `world-model/CLAUDE.md`, and all four agent-memory
files this stage wrote. Searched agent memory (`memory-search.py`) before starting; found and read
the architect/implementer/plan-aligner memories on this exact feature.

**"Moved verbatim" claim, checked against the actual diff, not taken on the implementer's word**:
`git show 480860fd` confirms `__init__.py`'s `dcs_to_wgs84`/`wgs84_to_dcs` are byte-identical except
a docstring and one error-message string; `projections.py` is a 100%-similarity pure rename (0
content changes, confirmed by `git show --stat`); `mgrs.py`'s original `wgs84_to_mgrs` and its
helpers (`_utm_zone`, `_utm_transformer`, `_BAND_LETTERS` etc.) are byte-identical in the new file,
with `mgrs_to_wgs84`/`wgs84_to_utm`/`utm_to_wgs84` appended, not interleaved. `dcs_to_wgs84_array`
moved to `arrays.py` unchanged apart from its docstring referencing the new module.

**Independently reran every check the implementer claims**, rather than trusting the log:

| Subproject | Command | Result | Matches log? |
|---|---|---|---|
| dcs-coords | `ruff format --check` / `ruff check` | pass / pass | yes |
| dcs-coords | `mypy src` / `mypy tests` (strict) | pass (4 files) / pass (2 files) | yes |
| dcs-coords | `pytest tests -q` | 35 passed | yes |
| dcs-coords | `fast-tests.sh dcs-coords` | 35 passed (smoke + 2 targeted) | yes |
| world-model | `ruff format --check` / `ruff check` | pass (122 files) / pass | yes |
| world-model | `mypy src` (strict) | pass (72 files) | yes |
| world-model | `mypy tests` | 119 errors | yes, exact count |
| world-model | `pytest tests -q` (PYTHONPATH incl. `../dcs-coords/src`) | 617 passed, 3 skipped | yes, exact |
| body-layer | `ruff format --check` / `ruff check` | pass (266 files) / pass | yes |
| body-layer | `mypy src` (strict) | pass (102 files) | yes |
| body-layer | `mypy tests` | 391 errors | yes, exact count |
| body-layer | `pytest tests -q -m "not slow"` | 4029 passed, 27 deselected, 4 xfailed | yes, exact |

`dcs-coords/.venv` did not exist in this worktree; created fresh per the task's instructions
(`python3 -m venv` + `pip install -e "./dcs-coords[arrays]" pytest ruff mypy numpy`). world-model
and body-layer checks ran against the **main checkout's** venv binaries by absolute path, cwd in
the worktree's own subproject directory, exactly as the implementer did and as the task
instructed. `body-layer/.venv` already has `lupa==2.8` installed (the implementer's prior fix to
the shared venv), so the full fast suite ran clean without re-fixing anything.

Also ran `/invariant-check`: all mechanically-checkable invariants PASS (no omniscience leak,
module independence, no `sys.path` smuggling outside `src/`'s sanctioned pattern, no
`BINOCULAR_RANGE_MULTIPLIER` return, no stray `print()`, no bare `except`). The two WARN
categories (`except: pass`, `# type: ignore`) have zero new occurrences from this stage — every
hit is pre-existing and outside `dcs-coords`.

### Checklist findings

**Install/consumption pattern** — correct and consistent everywhere. `dcs-coords/CLAUDE.md` and
root `CLAUDE.md` "Subprojects" both state relative-path install, never `pip install -e`, for
*consumers*; the only `pip install -e` in this stage is `dcs-coords`'s own dev venv setup, which is
not a consumer. `world-model/pyproject.toml` and `body-layer/pyproject.toml` both gained
`../dcs-coords/src` on `mypy_path` and `pythonpath`. Every `tools/*.py` script with its own
`sys.path.insert` pattern (grepped: 24 in world-model, `check_rules.py` in body-layer) gained the
matching second/third insert line — verified positively, not just by absence of a missing-import
error, by grepping every file that imports `dcs_coords` and confirming each has the insert.
`run-world-build.sh` is correctly left untouched, since `build_world_model.py`'s own
`sys.path.insert` already covers it (confirmed in the file). The two from-scratch subprocess
`PYTHONPATH` builders (`test_tuning.py` x4, `test_optic_policy.py` x1) — exactly the class of site
a plain import-statement grep cannot see — were found and fixed; grepped for any other
`"PYTHONPATH"` dict literal across both subprojects and found none missed.

**`subprojects.sh --code` / root CLAUDE.md** — ran it directly: `dcs-coords` appears in `--code`
output (has `pyproject.toml`) and correctly does not appear in `--roadmaps` (no `ROADMAP/`,
matching U5). `fast-tests.sh`'s `PP` variable correctly branches for `world-model` and
`body-layer`; `commit-quality-gate.sh`/`dod-check` were not found to reference `world-model/src`
anywhere else (grepped `.claude/`), so no second hard-coded list was missed.

**Main-checkout venv side effect** — noted per the task, not treated as a defect: the implementer
installed `lupa==2.8` (the exact pre-existing pin) into the main checkout's shared
`body-layer/.venv` to fix an unrelated, pre-existing environment gap (BL-17's dependency was never
actually installed there) blocking the full-suite run. This is a shared-venv side effect outside
this worktree's own tree, flagged in `implementation.md` and here for visibility; it is not part of
the Stage 1 diff and not something to revert, since it fixes a real gap and matches the already-
declared dependency version exactly.

**Round-trip/edge-case test coverage** — `mgrs_to_wgs84`/`wgs84_to_utm`/`utm_to_wgs84` are tested
against: every theatre's tmerc origin, the 36/37 zone boundary, Syria's band S/T boundary, Kola's
Norway zone-32 exception, and malformed-input rejection (empty string, garbage, bad zone/band,
mismatched digit counts). The round-trip tolerance (`abs=2e-5` deg, ≈2.2 m) is looser than the
plan's stated "within 1 m," but the test's own docstring explains why: `digits=5` **floors** to
the 1 m grid cell rather than rounding, so a worst-case ~1.4 m (√2 m diagonal) excursion before the
return conversion is expected, not a bug — a reasonable, stated margin, not slack review language.

**Comment pruning** (`docs/AGENT_ROLES.md`/`reviewer.md` "Checking a pruned comment block") — the
dated 2026-10-02 numpy-dependency comment in `body-layer/pyproject.toml` was deleted and replaced,
not silently dropped: the new comment keeps the same date, restates why the dependency was added,
and adds the new finding (now dead weight, kept declared on purpose) — supersession, correctly
marked, per `docs/PROCESS.md`'s rule. No `#:` tuning blocks exist in this diff (not applicable —
Stage 1 adds no behaviour-affecting constants) and no edge-case comment vanished without a test
appearing alongside it.

**Scope fit** — Stage 1 is exactly what the plan specifies: the library, the migration, the test
split (two tests stay in world-model because they depend on world-model-owned fixtures —
`control_points.py`'s `CONTROL_POINTS` and `query.describe`/`store.writer` — documented in both the
moved files' and the staying files' module docstrings, a defensible and *narrower* reading of
"with their control points" than the plan's wording might suggest, explained candidly in
`implementation.md`'s own "local, reversible decision" section rather than silently done). No
Stage 2 work leaked in (no `chartfit.py`, no fit tool, no `export_chart_control_features.py`).

**Tuning / vocabulary / provenance checklist items** — not applicable to this stage: no new
behaviour-affecting constants, no voice vocabulary, no DCS-internals claim encoded without a
`research/` entry (the moved `projections.py` registry's provenance was already established and is
carried unchanged), no mixed DCS+GIS feature invented here.

### Required Fixes

None.

### Optional Refinements

- `plans/hq-chart-layers/plan.md`'s own Stage 1 Affected-Files list for
  `world-model/src/raster/registration.py` says: *"Add one docstring line pointing at the new fit
  file, so that nobody mistakes it for the 32m answer."* This commit only updated the existing
  dotted-path reference (`coordinates.wgs84_to_dcs` → `dcs_coords.wgs84_to_dcs`); no new pointer
  line was added. This is defensible as written — "the new fit file" (`chartfit.py`/
  `syria-32m.json`) doesn't exist until Stage 2, so a forward pointer to a nonexistent file would
  itself be a small liability — but it means the plan's own checklist item for this file is not yet
  satisfied. Worth a one-line pointer (e.g., to `plans/hq-chart-layers/plan.md` Stage 2) when
  Stage 2 actually creates that file, so the confusion the plan is guarding against doesn't survive
  the gap between stages. Not a blocker: no behaviour or test depends on it, and it is squarely
  Stage 2's to pick up.

### Verdict
APPROVED

### Review Confidence
Full read. Every claim in `implementation.md` was independently verified against the diff or by
rerunning the check myself (not merely re-stated), including exact pass/fail counts for both
subprojects' full non-slow suites and both subprojects' `mypy tests` pre-existing-error counts.
The one gap found (registration.py's forward-pointer line) is cosmetic, explicitly deferred by its
own content rather than skipped, and does not affect behaviour, tests, or scope correctness.
