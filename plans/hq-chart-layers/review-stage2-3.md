### Review Summary

DCS World video game add-on context: `raster-chart-viewer` is a LAN-only browser viewer of DCS
World's own RasterCharts picture, plus an offline calibration tool; nothing here touches real
hardware or real-world systems.

**Scope**: RC-4 Stage 2.3 ("clicks"), range `e8344f68..dddb86f0` on `feature/hq-chart-layers`,
three code commits (`6c943cf6` clicks/seam toggles/undo/`--watch`, `80e50ca4` crossing-dot
rework) plus plan-log-only commits. Checked out `review-hq-2-3` at `dddb86f0` in this worktree,
per the brief. Full read of every changed file: `calibration.py`, `server.py`, `paper_sheets.py`,
`chartlines.py`, `fit_chart.py`, `calibration.js`, `drawing.js`, `index.html`, and all five
touched/new test files (Python and JS). Read `plan.md`'s Stage 2.3 section and revised-Stage-2
material in full, `implementation.md`'s Stage 2.3 and crossing-dot-rework sections plus the user
session notes and border report, and `review-stage2-1-2.md` for carried items.

**Checks run directly** (this worktree has no `raster-chart-viewer/.venv`; borrowed
`/home/sg/Code/DCS-petrobrain/raster-chart-viewer/.venv` per the brief's fallback, `PYTHONPATH`
per `pyproject.toml`):
- `ruff format --check .` — 53 files already formatted.
- `ruff check .` — all checks passed.
- `mypy --strict src` — success, no issues (14 files).
- `pytest tests -q` — 296 passed, 1 skipped (the pre-existing `pyproj`-missing cross-check in
  `test_projection_fit.py`), matching the log.
- `node --test tests/js/*.test.mjs` — 287 passed, matching the log. `node --check` on
  `calibration.js` and `drawing.js` also clean.
- Additionally ran the **full suite with `pyproj` actually installed** (a scratch venv built for
  this review, `pyproj==3.8.0` + `numpy`): `pytest tests -q` → **297 passed, 0 skipped** — the one
  skip resolves and nothing else changes. Confirms the skip is exactly what the log claims it is.

**Independent verification beyond reading** (per standing reviewer practice — verify by mutation,
not just by reading):
- **`_calibrate_watch_loop` exercised directly**, with a fake `http_json`/`sleep` — something no
  test in this diff does (the implementer's own "Notable Discoveries" flags this gap honestly,
  citing the missing `pyproj` venv). Using the scratch `pyproj` venv, I drove the real loop
  function through three poll iterations: no clicks yet → `PUT` shows `not_seam` (automation
  alone); a `seam_toggle` override arrives → the next `PUT` shows `seam`; the revision then holds
  steady → no further `PUT`. This proves the "override beats automation, answered within one poll,
  never a double-push on an unchanged revision" claim at the orchestration level the implementer's
  own tests could only prove one level down (`paper_sheets`/`chartlines`). See Optional
  Refinements — worth turning into a permanent test now that a `pyproj` venv is reachable.
- **`delete_click`'s "a failed delete never bumps the revision" claim**, verified by mutation: I
  temporarily made a 404 delete bump the revision before raising, confirmed
  `test_store_delete_click_unknown_id_is_404` goes red for exactly that reason, then reverted and
  confirmed a clean `git diff`. The test is load-bearing, not decorative.
- **Pen/chart-tool isolation while Calibrate is on**, confirmed by reading both sides of the gate:
  `drawing.js`'s own `onPress` bails whenever `state.mode === "hand"` (line 1859, pre-existing),
  and `calibration.js`'s `onCalibPress` only ever acts when `isHandMode()` is true — the two
  conditions are mirror images of the same `state.mode` value, so a pen stroke and a calibration
  tap can never both claim the same press. `isHandMode()` itself (new, `drawing.js`) is a narrow
  read accessor, not a duplicated check.

### Focus items, answered directly

- **Click routes and store — validation, caps, revision semantics, undo/delete**: solid. Every
  field in `parse_click_request` is validated (`kind` against `CLICK_KINDS`, `edge` against the
  existing `_EDGE_KEY_RE`, `override` against `OVERRIDES` or `None`, `lat`/`lon` as whole-degree
  integers in range, `px` finite and on the mosaic, `uncertainty_m` finite and bounded); every
  error is tagged `invalid_click` (never bleeding into `invalid_results`'s namespace). `add_click`
  stamps `id`/`created_at` server-side — never taken from the caller, which is the right call for
  provenance. `CLICKS_MAX` 429s rather than silently evicting (matches `sheets.py`'s own
  precedent, and the plan's bound). `delete_click` 404s on an unknown id **without** bumping the
  revision (verified by mutation above). Revisions: `clicks_revision` rises on every accepted
  click or undo, nothing else; the route tests prove the exact POST→GET→DELETE→GET sequence.
- **`--watch` correctness**: an override, once posted, is re-derived fresh from the full stored
  clicks list on *every* poll (`paper_sheets.overrides_from_clicks` + `chartlines.build_results`),
  so it beats automation on every re-run by construction, not by a one-time snapshot — confirmed
  both at the unit level (the implementer's own tests, 3 simulated iterations) and, in this
  review, at the orchestration level (`_calibrate_watch_loop` itself, see above). Server restart:
  `CalibrationStore._load` reads `calibration-<terrain>-<tier>.clicks.json` back from disk at
  construction, so a restart loses nothing. `results: null`: `_calibrate_watch_loop` treats a
  `GET` whose body isn't a dict, or whose `clicks_revision` isn't an int, as "try again next
  tick" rather than crashing — correct defensive handling for a page that hasn't been online yet.
- **`calibration.js`'s `decideTap` state machine**: correct and well-isolated. `moved` (drag) is
  checked first, unconditionally, before anything else. While a dot is flagged, the only question
  asked is "is this hit the *same* flagged crossing" (→ cancel); every other outcome, including a
  seam segment sitting right under the tap, is `place` — `hit.kind` is never read again in that
  branch, so the precedence is structural, not a special case, exactly as the implementation log
  claims. Verified directly in the JS test file (`decideTap`'s five transitions, including the
  precedence case and the drag-while-flagged case) and by re-reading the function: the unflagged
  `seam_toggle`/no-op branch is genuinely unreachable while `flagged !== null`.
- **Tap vs drag, hit-testing**: `isTap` uses the same screen-px slop convention as the page's own
  middle-click detection; `hitTest` only considers segments currently *drawn* (`segmentStyle(...)
  .visible`), so an invisible plain graticule line with "lines" off is never a target — matches
  the stated rationale ("nothing un-drawn is an obvious target"), and is exactly what let Stage
  2.3 turn the dashed "unsure" seams into correctly-captured tap targets per the user's look #1
  feedback. A crossing wins a tie against a segment at the same distance (tested).
- **Flagged dot vs seam precedence**: covered above — structural, tested, correct.
- **Pen/chart tools untouched while Calibrate is off or not in Hand mode**: confirmed above by
  reading both gates. When Calibrate is off, `onCalibPress` returns before even checking hand
  mode, so nothing about this stage's code runs at all. Neither `calibration.js` nor its new
  `isHandMode()` accessor ever calls `stopPropagation`/`preventDefaultAction`, so a drag still
  pans exactly as before and a press already claimed upstream (chart-tools.js's capture-phase
  listener) never reaches this module — unchanged mechanism, correctly reused.
- **The agent's flag that `parseResults` now parses `body.clicks` before the `results` early
  return**: checked directly in `calibration.js` — `out.clicks` is populated from `body.clicks`
  *before* the `if (!out.changed || !results...) return out;` guard, so a `results: null` /
  `chart_changed: true` body still carries clicks. Tested explicitly
  (`"parseResults parses clicks even when results is null"`). This is exactly the fix the
  Stage 2.1/2.2 nesting would have silently dropped, and the implementer flagged it for the
  reviewer unprompted — correct, and correctly self-flagged.
- **Test adequacy**: good depth throughout — Python and JS tests exercise the specific failure
  modes this stage cares about (override-beats-automation across repeated calls, the exact tap
  sequencing, malformed clicks of every kind, the 2 MiB/256 KiB cap boundary carried over from
  the prior review's optional suggestion). One real gap, confirmed and independently closed by my
  own mutation above rather than left unverified: `_calibrate_watch_loop` itself is untested in
  the committed suite (see Optional Refinements).
- **Does Stage 2.4 need anything from 2.3's data model now?** Yes, one thing, and it needs a
  decision before Stage 2.4 is built, not a 2.3 code fix. `CLICK_KINDS`'s `seam_toggle` can only
  toggle an edge matching `_EDGE_KEY_RE` — a whole-degree graticule crossing pair (`m37:35`,
  `p37:35`-shaped). The user's border report (`implementation.md`, "User border report") measured
  a real seam that does **not** sit on a degree line (about 36.19–36.24N from the chart's west
  edge to 32.94E, then south). That measurement was captured *outside* this stage's schema
  entirely — a one-off, gitignored `calibration-Syria-32m.user-borders.json` that no code in this
  diff reads, writes, or even imports; `grep -rn "user-borders" raster-chart-viewer/` finds
  nothing but the implementation-log sentence describing it. The plan's own "Risks & Unknowns"
  already named this exact risk ("do not build a free-form seam tool unasked"), so Stage 2.3 was
  right not to speculatively extend the click schema for a case that, at the time, hadn't been
  confirmed to exist. It has now been confirmed to exist. Before Stage 2.4 is implemented, the
  plan needs an explicit decision (a numbered `U`-item, not an ad hoc file) for how a
  non-degree-aligned seam enters the data model — a new click kind carrying an arbitrary polyline,
  an extension to the edge-key format, or something else — because `paper_sheets.py`'s edge model,
  `calibration.py`'s `_EDGE_KEY_RE`, and the results document's `segments[].id` pattern are all
  currently built around the whole-degree assumption, and Stage 2.4 will need to decide whether
  to extend that assumption or special-case around it. This is a flag for the next Architect pass,
  not a defect in the commits under review.

### Required Fixes

- **`tests/test_chartlines.py:364` fails `mypy --strict`**, introduced by this diff's own new
  test (`test_build_results_override_beats_automation_on_every_repeated_call`):
  `overrides = {"p36:35": "seam"}` infers as `dict[str, str]` (no contextual expected-type to
  narrow the literal, since the dict is built on its own line rather than passed inline — the
  pre-existing `test_build_results_applies_an_override` avoids this by passing its dict literal
  directly as the call argument), so passing it to `build_results(survey, overrides, ...)` —
  typed `dict[str, Override]` i.e. `dict[str, Literal["seam", "not_seam"]]` — is an `arg-type`
  error. Reproduced directly: `mypy --strict tests/test_chartlines.py` → exactly this one error.
  Confirmed it is new, not part of this subproject's existing (unrelated) 14-error baseline
  across `test_warmup.py`/`test_discovery.py`/`test_ddsmip.py`/`test_cache.py` — none of those
  files are touched by this diff (`git diff e8344f68..dddb86f0 --stat` on them is empty).
  `commit-quality-gate.sh` only runs `mypy src`, so this would not have blocked the commit
  mechanically, but it is a genuine strict-mode defect in code this diff added, in a file the
  prior Stage 2.1/2.2 review explicitly held to this bar ("mypy --strict … all four new test
  files — success, no issues"). One-line fix: annotate the variable, e.g.
  `overrides: dict[str, Override] = {"p36:35": "seam"}` (the file already imports a sibling name,
  `GridEdge`, from `raster_chart_viewer.paper_sheets`, where `Override` is also defined — or
  import it from `chartlines`, which already re-exports it for its own `build_results` signature).

### Optional Refinements

- **`_calibrate_watch_loop` has no test in the committed suite** (the implementer's own "Notable
  Discoveries" says so plainly, and names the reason: no `pyproj` venv was reachable in that
  session). I independently built a scratch `pyproj`+`numpy`+`pytest` venv and exercised the real
  function directly — it behaves exactly as claimed (see "Independent verification" above). Since
  a working venv is now known to be obtainable, a permanent test gated behind
  `pytest.importorskip("pyproj")` (matching `test_projection_fit.py`'s own existing pattern)
  exercising `_calibrate_watch_loop` with a fake `http_json`/`sleep` would close this gap for
  real, rather than relying on the lower-level `paper_sheets`/`chartlines` tests to stand in for
  it. Not required — I've independently confirmed the behaviour is correct — but cheap to add and
  closes a test gap the implementer flagged honestly rather than hid.
- **The `main`-branch URL-params collision flagged by the Stage 2.1/2.2 review is still
  unresolved** (`pageParams`/`?terrain=` in `index.html` vs. `main`'s `URL_PARAMS`/`matchName`
  mechanism). This stage didn't touch that code and wasn't expected to — carrying the item forward
  for whoever merges this branch, as the prior review already flagged it as a merge-time
  resolution, not a defect to fix mid-stage.
- **An unrelated, informational observation, not a code issue**: `mypy --strict tools/fit_chart.py`
  reports **0 errors** in this worktree/venv, where the implementer's own log and the prior
  review both state (and I independently reproduced, in an isolated `/tmp` copy of the real
  `dcs_coords` package with the identical `mypy_path` config) a 2-error `pyproj`-missing baseline.
  I spent real effort chasing this (toy reproductions, cache clearing, `-v` logs, bytecode/stub
  searches) and could not identify the mechanism — it is not a stale `.mypy_cache` (confirmed
  fresh with `--no-incremental` after `rm -rf .mypy_cache`, and the verbose log shows `dcs_coords`
  genuinely being parsed), not a stray local `pyproj` shim on the resolved paths, and not a
  bundled-stub fallback (mypy's own vendored `typeshed/stubs/` has no `pyproj` entry). Whatever
  the cause, it makes the check *pass* where it was expected to show 2 pre-existing, unrelated
  errors — not a regression, and not blocking. Flagging only so a future reviewer doesn't waste
  the same effort, and because this project's own standing practice (memory:
  `feedback_rerun_mypy_dont_trust_log.md`, `feedback_verify_mypy_cwd_claims_by_reproduction.md`)
  is exactly "don't trust a reported baseline, reproduce it" — which is what surfaced this.

### Checklist evidence (beyond the above)

- **Sane values / NaN/Infinity**: every new float boundary in this diff goes through
  `math.isfinite` at the parse — `parse_click_request`'s `px`/`uncertainty_m` via `_finite`
  (threaded with the new `error` parameter so click errors read `invalid_click`), and
  `chartlines._finite_float` now guards the on-disk survey cache too (the prior review's optional
  suggestion, implemented here).
- **Type hints / mypy --strict**: clean across `src` (confirmed directly) and `tools/chartlines.py`
  (confirmed directly); the one new test-file regression is called out above as a Required Fix.
- **Coordinate math stays in the dedicated subsystem**: unchanged by this stage — `calibration.py`
  and `paper_sheets.py` still never import `dcs_coords`/pyproj; that stays confined to
  `fit_chart.py`, per the plan's "Where code runs" split. `calibration.js` holds no lat/lon maths,
  only chart-px geometry (confirmed by reading every function).
- **No writes to the DCS install; read-only extraction**: unaffected by this stage; no new
  zip/file access was added (clicks and results are stored under `--state-dir`, which was already
  reviewed and gitignored).
- **No raw/generated chart data staged for commit**: confirmed — `git diff --stat` on this range
  shows only code, tests and the plan log; no `state/`, `fits/`, or scratch artifacts.
- **Tuning mechanism**: no new behaviour-affecting constant was added by this stage beyond
  `CLICKS_MAX`/`CLICK_UNCERTAINTY_M_MAX`/`WATCH_POLL_S`/`TAP_SLOP_SCREEN_PX`/
  `HIT_RADIUS_SCREEN_PX`, all plain module constants with `#:`/comment provenance citing the plan
  figures directly ("25 screen px", "2 s poll"), correctly not routed through the body-layer-only
  tuning loader.
- **Module responsibility / scope fit**: `calibration.py` still only validates/stores/serves
  (no fitting logic, as its own docstring states and `add_click` explicitly disclaims); the actual
  per-sheet fit stays Stage 2.4's. `paper_sheets.overrides_from_clicks` deliberately takes plain
  mappings rather than a `calibration.py` type, keeping the pure offline-reusable module decoupled
  from the runtime store — consistent with the existing `chartfit_solve.py` precedent this
  subproject already follows.
- **Co-moving fields**: `clicks_revision` increments and persists before any 2xx/201 the route
  sends (`add_click`/`delete_click` both do the bump, mutate, and `_persist_clicks()` inside the
  same lock as the response they return); `results.based_on_clicks_revision` vs. the live
  `clicks_revision` is still checked by the pre-existing `put_results` stale-check, unchanged by
  this diff. On the page side, `state.flagged` and `state.undoStack` are both explicitly cleared
  on a terrain/tier switch (`onTierOpened`), so neither leaks across charts.
- **Comments pruned**: the implementer's own "Comments pruned" sections for both commits report
  nothing cut (every touched comment was either rewritten in place because the code it described
  changed directly, or untouched). Spot-checked the two comment blocks named
  (`calibration.py`'s module docstring, `calibration.js`'s module header) — accurate; nothing
  durable or a dated quote was lost.

### Verdict
APPROVED WITH MINOR FIXES

The one required fix is a one-line type annotation in a new test, with no behavioural
consequence. Everything else checked — click validation/caps/revision semantics, undo/delete
correctness (verified by mutation), `--watch`'s override-beats-automation guarantee (verified at
the orchestration level, not just the unit level the implementer's own tests reached),
`decideTap`'s precedence rules (structural and tested), tap/drag/hit-testing, pen-and-chart-tool
isolation, the `parseResults`-before-`results`-return fix, and every invariant on the checklist —
held up under direct reading and independent reproduction. The Stage 2.4 data-model question (the
off-grid border) is answered above: it needs a plan decision before that stage is built, not a
fix to this one.

### Review Confidence
Full read of every file in the `e8344f68..dddb86f0` diff (Python and JS, source and tests), plus
re-reading the Stage 2.1/2.2 review and the full revised-Stage-2 plan section. All four check
commands run directly against the reviewed sha. Three independent empirical probes beyond reading:
a full `pytest` run with `pyproj` actually installed (scratch venv), a direct drive of
`_calibrate_watch_loop` through a fake HTTP/clock harness, and a live mutation of `delete_click`
to confirm its own regression test is load-bearing. The `mypy`/`pyproj` baseline discrepancy was
investigated at length (see Optional Refinements) but left unresolved as an informational note
since it is strictly in the "better than claimed" direction, not a defect.
