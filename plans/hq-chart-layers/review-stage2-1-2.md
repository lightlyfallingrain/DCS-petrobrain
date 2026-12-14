### Review Summary

DCS World video game add-on context: `raster-chart-viewer` is a standalone chart-viewer tool; no
Petrovich behaviour depends on it, and nothing here touches real hardware.

Reviewed against a diverged base. HEAD at session start (`1acf7876`, `worktree-agent-a0dd792bbcc6c1aaa`)
and the target sha `91365336` (branch `feature/hq-chart-layers`, checked out elsewhere at
`/home/sg/Code/DCS-petrobrain-hq-layers`) are mutually non-ancestors — confirmed both directions
with `git merge-base --is-ancestor`. Per the brief's own authorisation (tree clean, no commits of
my own), checked out a new local branch `review-hq-chart-layers-stage2` at `91365336` to review
and run checks against directly, rather than trying to merge or touching the other worktree.

**Scope 1 — Stage 2.1/2.2** of `plans/hq-chart-layers/plan.md` "Stage 2, revised (U10/U11)",
commits `9ef68ac6`, `9134d7c8`, `91365336` (diffed against `e32ce54d`, the tip of the prior stage,
to isolate exactly this batch: 4,404 insertions across `tools/chartlines.py` (1,451 lines, new),
`paper_sheets.py` (new), `calibration.py` (new), `server.py`, `static/calibration.js` (new),
`static/index.html`, `tools/fit_chart.py`, and five test files). Full read of every changed file.

**Scope 2 — the earlier Stage 3-4 Required Fix 1** (`review-stage3-4.md`): confirmed
`158a0f43` is an ancestor of `91365336` (in the reviewed tree), re-read the two tests it added
(`test_reload_off_chart_under_new_fit_falls_back_to_stored_px`,
`test_reload_on_chart_under_new_fit_recomputes_px`), and ran them directly — both pass, and both
assert distinct, concrete numeric outcomes (fallback keeps the stale px; recompute doubles it under
a doubled-scale piece), matching the commit message's counterfactual claim. **Required Fix 1 is
resolved.**

**Scope 3 — interaction with `main`'s URL params**: real collision found, detailed below.

**Checks run directly** (main checkout's venv borrowed by absolute path; this worktree has none —
`/home/sg/Code/DCS-petrobrain/raster-chart-viewer/.venv`, confirmed complete first):
- `ruff format --check .` — 53 files already formatted
- `ruff check .` — all checks passed
- `mypy --strict src` — success, no issues (14 files)
- `mypy --strict tools/chartlines.py` and the four new test files — success, no issues
- `mypy --strict tools/fit_chart.py` — 2 pre-existing `pyproj`-missing errors via `dcs_coords`,
  matching the implementation log's own claim; not introduced by this diff (the project venv has no
  `pyproj`, documented seam)
- `pytest tests -q` — **259 passed, 1 skipped**, matching the log exactly
- `node --test tests/js/*.test.mjs` — **267 passed**, matching the log exactly

**Independent verification beyond reading** (per standing reviewer practice — "verify by
mutation", and the `SheetStore` stress-test precedent on this same feature):
- **`CalibrationStore` thread-safety stress test**: wrote a standalone script, 8 writer threads x
  200 `put_results` + 8 reader threads x 400 `get` hammering a single store concurrently (a tighter
  version of the `SheetStore` script this feature's Stage 3/4 review used). Zero errors, and the
  on-disk file's revision matched the in-memory revision exactly after the run. The lock design
  holds under real concurrent load, not just on a read.
- **The "2 MiB, not 256 KiB" body-cap deviation**: rather than trusting the module comment, spun up
  the real `RasterChartViewerServer` test fixture and `PUT` a 273,390-byte results document (valid
  shape, above `sheets.BODY_MAX_BYTES` = 262,144, below `calibration.RESULTS_BODY_MAX_BYTES` =
  2,097,152) — got **200**, proving the raised cap is actually wired through `_read_json_body`'s new
  `max_bytes` parameter for this route, not silently still capped at the smaller sheets value. No
  existing test in `test_calibration.py` proves this distinction (its own over-cap test only proves
  the *upper* bound); see Optional Refinements.

### Required Fixes

- **`server.py`'s `_read_json_body` docstring still names `BODY_MAX_BYTES` as the fixed ceiling,
  but the method this diff changed now takes a caller-supplied `max_bytes` parameter** (used by the
  new calibration route with `RESULTS_BODY_MAX_BYTES`, a different value). The docstring reads "a
  `Content-Length` that is missing, not an integer, or over `BODY_MAX_BYTES` is 400" — this is now
  wrong for any caller that passes a different cap. This is exactly the method the Implementer
  changed in this diff, standing right next to the stale sentence (`.claude/agents/implementer.md`,
  "Prune the comment you are standing next to") — a one-line fix: s/`BODY_MAX_BYTES`/`max_bytes`/,
  with a note that it defaults to `BODY_MAX_BYTES` unless a route passes its own.

### Optional Refinements

- **`server.py`'s module docstring was not updated for the new calibration routes.** It documents
  the tile/terrain routes and the HQ chart-layers routes (`sheets.SheetStore`) by name, but has no
  equivalent paragraph for `/api/v1/calibration/...` or `do_PUT` (which is new in this diff — the
  sheet-store routes use `do_POST`/`do_DELETE` only, per the docstring's own line 35). Low cost to
  add a short paragraph alongside the existing HQ one; this project has hit the same "module
  docstring left behind a batch of route additions" gap before on this subproject (reviewer memory:
  `project_rc3_doc_currency_gap_recurring_at_reviewer_not_structural.md`).
- **No test proves the raised 2 MiB cap is actually reachable, as opposed to only its upper
  bound being enforced.** `test_route_put_body_over_cap_is_400` only checks a body just over
  `RESULTS_BODY_MAX_BYTES` fails; nothing in the suite checks a body between 256 KiB and 2 MiB
  succeeds (which is the entire point of the deviation — Syria's real ~20-25-sheet map is expected
  to land somewhere in that range). I verified this behaviour directly (see above) and it is
  correct; a permanent regression test adapted from my probe (a ~1,200-segment valid document,
  ~270 KB, asserting 200) would be cheap and would catch a future accidental revert to the smaller
  cap. Not required — I've already independently confirmed the behaviour — but worth adding before
  the real Syria map (closer to the cap's intended range) is first pushed for real.
- **`chartlines.survey_from_json`'s float reads (`_px_load`, `Profile` field reconstruction) have
  no `math.isfinite` check**, unlike every other parse boundary in this diff (`parse_seed`,
  `calibration.parse_results`). This is the tool's own on-disk survey cache (keyed by
  `SURVEY_VERSION` + content hash, never shared, never reaching the aircraft/game runtime), so a
  corrupted cache file fails loudly on the next `float()`/arithmetic step rather than silently
  emitting an implausible value — low severity, and outside the standing rule's clear intent
  (checking input *from outside the process*, i.e. untrusted). Worth a one-line note if this cache
  format is ever read by anything other than the tool that wrote it.

### Interaction with `main`'s URL params — real collision, needs resolution at merge

`main` already carries RC-3's U56 (`feature/rc3-url-params`, merged `251daa1b`): a module-scope
`URL_PARAMS = new URLSearchParams(...)`, `URL_TERRAIN`/`URL_TIER` globals, a case-insensitive
`matchName(wanted, names)` helper with a `console.warn` fallback for an unknown terrain, and
`populateTiers(terrain, wantedTier)` taking the tier as a second argument — all inside the same
`fetchJson("terrains").then(...)` callback this branch also touches.

This branch (Stage 2.2) adds its **own**, independent `pageParams = new URLSearchParams(...)`
in the same inline `<script>` block, with its own simpler `?terrain=` resolution
(`data.terrains.indexOf(wanted) >= 0 ? wanted : data.terrains[0]`) — exact-case match only, no
`?tier=` support, no console warning on a miss — plus the new `?calibrate=1`/`&lines=1` reads that
feed `calibrationController`'s `initiallyOn`/`initiallyLines`.

**What will collide on merge:**
- Two independent `URLSearchParams` instances (`URL_PARAMS` vs `pageParams`) doing overlapping work
  in the same function.
- This branch's `?terrain=` resolution is a regression against `main`'s if both land as-is: no
  case-insensitivity, no `?tier=`, no `console.warn` fallback — whichever one executes last in the
  merged `fetchJson(...).then(...)` body wins, and if `main`'s runs first and this branch's runs
  second (or vice versa), one of the two `populateTiers(...)` calls is dead code at best, or they
  fight over the same `terrainSelect.value`/`populateTiers` call at worst.

**Recommended resolution at merge**: keep `main`'s `URL_PARAMS`/`URL_TERRAIN`/`URL_TIER`/
`matchName`/`console.warn` mechanism as the one canonical URL-param resolver (it already does more
— case-insensitive match, `?tier=` support, a visible fallback warning). Delete this branch's own
duplicate `pageParams`/`?terrain=`/`populateTiers(first)` block entirely, and have
`calibrationController`'s `initiallyOn`/`initiallyLines` read `URL_PARAMS.get("calibrate")` /
`URL_PARAMS.get("lines")` instead of standing up a second `URLSearchParams`. This is a merge-time
fix, not a Stage 2.1/2.2 defect — the code as written is internally correct and fully tested on its
own branch — but it should not be allowed to land unresolved: a naive textual merge would silently
produce two independent URL-param readers in the same file, one of them a quiet regression.

### Checklist evidence (beyond the above)

- **Sane values / NaN/Infinity**: every float parsed from outside the process in this diff's new
  code goes through `math.isfinite` at the parse — `chartlines.parse_seed` (seed px, with explicit
  `bool` exclusion), `calibration._finite`/`_whole` (used consistently through `parse_results` for
  every px, jog, tint-step and residual field), and the server's pre-existing
  `_reject_json_constants` (reused unchanged for the new PUT route, refusing the non-standard
  `NaN`/`Infinity`/`-Infinity` JSON tokens before they reach `isfinite`).
- **Type hints / mypy --strict**: clean across `src`, `tools/chartlines.py`, and all four new test
  files (independently reproduced, see Checks above).
- **Coordinate math stays in the dedicated subsystem**: `paper_sheets.py` and `chartlines.py` do
  all lat/lon <-> chart-px work through `chartfit_solve.ProjectionModel`/`fit_projection_model`
  (existing); neither module touches `dcs_coords`/pyproj at all (that stays in `fit_chart.py`,
  per the plan's "Where code runs" split) — confirmed by reading every import line in both new
  modules.
- **No writes to the DCS install; read-only extraction**: `ChartPixelSource`/`ChartPixelSource.window`
  only ever call the existing `discovery`/`ddsmip` read path; `chart_fingerprint` (new, in
  `calibration.py`) opens zips with `zipfile.ZipFile(zip_path)` for reading only (no write mode, no
  extraction to disk).
- **No raw/generated chart data staged for commit**: the survey cache (`--cache-dir`, gitignored),
  the calibration state dir (`--state-dir`, gitignored, `U12`'s `fits/` included), and the test
  fixtures all stay off the commit — confirmed by `git diff --stat` showing only code/tests/plan
  docs in the actual commits, and by the plan's own "Storage" table matching what the code does.
- **Tuning mechanism**: every new behaviour-affecting threshold (`MIN_CONTRAST`, `MAX_FWHM_PX`,
  `MIN_COVERAGE`, `JOG_SEAM_PX`, `TINT_STEP_RATIO`, `TINT_MIN_STEP`, etc.) is a plain module
  constant with a `#:` comment citing its source (the plan's own figures, or "run 4's figure") —
  correctly noted as "the tuning loader exists only in body-layer" rather than improvised, matching
  root `CLAUDE.md`.
- **Nothing tuned to fake a result**: cross-checked the thresholds' own comments against the plan
  text they claim to come from (`MIN_CONTRAST`/`MAX_FWHM_PX`/`MIN_COVERAGE`/`JOG_SEAM_PX` all cite
  "run 4" or quote the plan's own numbers verbatim; `TINT_STEP_RATIO = 3.0` is the plan's literal
  "3x the within-side variation"). The real run's outcome — only 2 of an expected ~20-25 paper
  sheets assembled, with many real seams not closing — argues against tuning toward a target count:
  if anything the current thresholds under-call seams, which is the direction Stage 2.3's clicks
  exist to correct, not a result that was shaped to look complete.
- **Scope fit**: Stage 2.1/2.2 code does not reach into `chartfit.py`'s regions or `sheets.py`'s
  polyline split (correctly Stage 2.5's job), does not compute verdicts or requested clicks
  (correctly Stage 2.4's — `build_results` sets both to empty/`None` by design, with a docstring
  saying so), and does not add click capture routes (correctly Stage 2.3's). No scope drift found.
- **Module responsibility**: `chartlines.py` (offline, decodes pixels, never decides) and
  `paper_sheets.py` (pure, decides, never looks at pixels) keep the same offline-half/decision split
  as the existing `chartfit_solve.py` precedent, matching the plan's own stated intent.
- **Known-acceptable items, not failed on, per the brief**: Stage 2.1's "reproduce run 4's jog
  table within 2 px" check was not met (by-eye crops instead support the conclusion that run 4's own
  table was wrong, not this localiser); only 2 paper sheets assembled instead of the expected
  ~20-25 (many real seams don't close on automated signs alone, which Stage 2.3's taps exist to
  fix). Both are reported plainly in `implementation.md`'s "Notable Discoveries", not hidden.
- **Testing depth, not just decorative**: `test_paper_sheets.py`'s `assemble_sheets` cases
  specifically include "joins around a seam that does not close" and "unsure edge does not join and
  flags both sides" — i.e. tests for exactly the failure mode the real run hit, not only
  happy-path cases. `test_classify_edge`'s parametrisation pins the exact semantics (a `tint=False`
  alone, with no positive sign, is `not_seam`, not `unsure` — confirmed by reading the parametrised
  cases directly, not just the function body).
- **Co-moving fields** (Stage 2.1/2.2 slice only — clicks/overrides are Stage 2.3, not yet wired):
  `CalibrationStore.put_results` checks `based_on_clicks_revision > clicks_revision` and refuses
  409 `stale` before accepting, and `chart_fingerprint` mismatch is checked before the revision
  check — both inside the same lock acquisition as the write, so no interleaving window.

### Verdict
APPROVED WITH MINOR FIXES

The one required fix (the `_read_json_body` docstring left naming the now-superseded fixed
`BODY_MAX_BYTES` after the method itself was generalised to take a caller-supplied cap) is a
one-line documentation correction with no behavioural change needed. Everything else checked —
thread safety (independently stress-tested), the raised body cap (independently proven reachable,
not just bounded), NaN/Infinity handling, coordinate-subsystem boundaries, read-only DCS access,
scope fit against the plan, and test depth on the exact failure modes the real run hit — held up.
The earlier Stage 3-4 Required Fix 1 is confirmed resolved and still passing in this tree. The
`main`-branch URL-param collision is real and must be resolved deliberately at merge time (see
above) — not a defect in this branch's own code, but a trap for a naive merge.

### Review Confidence
Full read of every file in the Stage 2.1/2.2 diff (`chartlines.py`, `paper_sheets.py`,
`calibration.py`, the `server.py`/`static/*` changes, `fit_chart.py`'s new `calibrate` command, and
all five touched/new test files), plus the earlier Stage 3-4 fix's two tests. All four check
commands (`ruff format`, `ruff check`, `mypy --strict`, `pytest`, `node --test`) run directly
against the reviewed sha, not taken from the log. Two independent empirical probes beyond reading
(the `CalibrationStore` concurrency stress test; the body-cap reachability test against a live
server fixture). The `main`-interaction section is based on reading `main`'s actual
`index.html` via `git show main:...` (objects shared across worktrees), not assumed from the
orchestrator's summary.
