# Review: RC-4 fixes for performance-batch-2 and security-batch-2 (RC-B11)

DCS World video game add-on context: `raster-chart-viewer` is a LAN-only browser viewer of the
game's own RasterCharts pictures; this reviews two commits on `feature/hq-chart-layers` that
answer `plans/hq-chart-layers/performance-batch-2.md` and `security-batch-2.md`
(`88dfc46d`, `a48d404b`), tip verified at `a48d404b4d8efb3dd89d81a125250f71a11b31eb`.

### Review Summary

Both change requests are correctly and completely fixed, each verified by direct mutation
(breaking the fix and confirming the relevant test goes red), not just by reading.

- **`[[RC-B11]]`** (Security, CPU exhaustion via `split_segment`'s unindexed piece scan): fixed by
  (a) `FIT_PIECES_MAX = 1000` capping a fit's own piece count at parse time, and (b) `split_segment`
  pre-filtering to the pieces whose box touches the segment's own box (`near`) before sampling.
  Proved mathematically and by direct reproduction that a `PolyPiece`'s box always bounds its true
  (possibly rotated) polygon region, so the filter can never exclude a piece that actually contains
  a sample point — confirmed with a constructed rotated-diamond region whose bbox is much larger
  than the true shape. Mutating the filter's bounds to be too tight turns the comprehensive
  12x12-grid test (`test_split_segment_matches_a_scan_of_every_piece`) red immediately (`8 <= 1`
  failure, reproduced live). Removing the `FIT_PIECES_MAX` check turns
  `test_load_fit_rejects_more_pieces_than_any_chart_has` red. The exact boundary (1000 accepted,
  1001 rejected) is correct, verified by direct reproduction, though no test pins the
  accepted side explicitly (see Optional Refinements).
- **Performance-batch-2's second NOW item** (`calibrate --watch`'s ~20 s full re-read per click):
  fixed with a different, arguably cleaner mechanism than the performance review's own suggested
  `(model, edge-states)` memo key — `RememberingSource`/`_once` memoize the two actual
  picture-reading primitives (`line_hits`, `read_ticks`) directly on their own explicit arguments,
  sidestepping the review's own flagged risk ("the one judgment call is picking a key precise
  enough that a real change is never missed") entirely, since the key is exactly what the result
  depends on. Mutating the memo key (dropping `args`) turns
  `test_a_second_reading_remembers_and_agrees` red immediately. Traced every direct
  `source.window(...)` call site in `graticule.py` and confirmed each sits *inside* `line_hits` or
  `read_ticks` (the one in `chartlines.py` belongs to `survey_graticule`, the separately-cached
  first pass per `project_rc4_calibration_overlay_cost_shape`, not the per-click path) — no
  uncached picture read survives in the per-click loop.
- Both commits' claimed numbers match the committed roadmap/commit-message figures (14 s -> 0.7 s;
  2.3 s -> 0.06 s; ~20-27 s -> 0.3 s after first read), and `[[RC-B11]]`'s roadmap entry accurately
  records what was built, not an aspirational description — the "Fixed 2026-12-14, in the same
  batch" wording holds up against the code.
- `plan.md`'s two wording edits in `a48d404b` ("flight check" -> "desk check") just catch up stale
  text to the already-recorded `U22` decision (plan.md, `#### U22 (user, 2026-12-14)`); not a new,
  undocumented decision smuggled into a fix commit.

**Checks, from `raster-chart-viewer/`:**
- `ruff format --check src tests tools`: 40 files already formatted.
- `ruff check src tests tools`: all checks passed.
- `.venv/bin/mypy src` (CWD-run, strict): success, 14 source files.
- `MYPYPATH=src:tools:../dcs-coords/src` fitvenv `mypy --strict tools/graticule.py
  tools/fit_chart.py tests/test_graticule.py tests/test_chartfit.py`: success, 4 source files.
- `pytest tests/ -q` (full subproject suite, `PYTHONPATH=src:tools`): **395 passed, 2 skipped**
  (the 2 skips are `test_fit_chart_watch.py`'s pre-existing `pytest.importorskip("pyproj")` guard,
  unrelated to this batch).

### Required Fixes

None.

### Optional Refinements

- **`line_hits`'s memoized return value is a mutable `list[LineHit]`.** No current caller mutates
  it in place (checked every call site: all either iterate read-only or build a new list/dict from
  it), so this is not a live bug, but nothing stops a future caller from doing `hits.sort(...)` or
  `.append(...)` and silently corrupting the shared cache entry for every later call with the same
  key. Returning a `tuple[LineHit, ...]` (matching `SideRead.points`'s own existing convention
  elsewhere in this file) would make the invariant structural instead of a convention nobody
  checks. (Optional — low risk today, cheap to harden.)
- **No test pins the accepted side of the `FIT_PIECES_MAX` boundary.**
  `test_load_fit_rejects_more_pieces_than_any_chart_has` only tests `FIT_PIECES_MAX + 1`; there is
  no `test_load_fit_accepts_exactly_the_piece_cap`-shaped test for exactly `FIT_PIECES_MAX`.
  Verified correct by direct reproduction during this review (1000 accepted, 1001 rejected), but a
  future off-by-one slip (`<` instead of `<=`) would not be caught by the existing suite. (Optional
  — the comparison is a one-line `<=`, low risk, but cheap to pin.)
- **`_once`'s key building (`args`/sorted `kwargs`) is currently never exercised with a keyword
  argument** — every call site to `line_hits`/`read_ticks` is fully positional, so the `kwargs`
  branch is dead in practice. A future call mixing positional and keyword forms for the same
  logical argument (e.g. `read_ticks(source, path, max_phase=0.3)` vs
  `read_ticks(source, path, 0.0, 0.3)`) would silently miss the cache rather than error, since the
  two calls hash to different keys for what should be the same cached read. Not a present risk;
  worth a one-line docstring note if this helper is ever reused elsewhere. (Optional.)

### Verdict
APPROVED

### Review Confidence
Full read of both commits' diffs (`chartfit.py`, `graticule.py`, `fit_chart.py`, both test files,
the roadmap/plan bookkeeping). Correctness verified by direct mutation of both the `near`-filter
bounds and the `_once` memo key (each turns the relevant test red), by a constructed
rotated-polygon reproduction of the `PolyPiece` box-vs-region relationship, and by tracing every
`source.window(...)` call site in `graticule.py` to confirm none bypasses the new cache in the
per-click path. All specified checks (ruff format/check, mypy strict via both the subproject venv
and the fitvenv, and the full `pytest` suite) run and passed directly, not assumed from the commit
message.
