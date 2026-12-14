### Review Summary

Reviewed commits `eee6b7ab` (Stage 3: `chartfit.py`, `sheets.py`, `server.py` API) and `e3301a9c`
(Stage 4: `drawing.js` HQ marks, `hq-sheets.js`, `index.html` wiring, `tools/send_test_sheet.py`)
against `plans/hq-chart-layers/plan.md` and `implementation.md`. Video game add-on context
(DCS World chart viewer tool; no Petrovich behaviour depends on this).

Full read of `sheets.py`, `chartfit.py`, the HTTP-handler half of `server.py`, `drawing.js`'s HQ
additions, `hq-sheets.js` in full, and the layer-bin wiring in `index.html`. Full read of
`tests/test_sheets.py`, `tests/test_chartfit.py`, the HQ-relevant parts of `tests/test_server.py`,
and `tests/js/hq-sheets.test.mjs`/`drawing.test.mjs`'s HQ tests.

**Checks run** (`raster-chart-viewer/.venv` borrowed by absolute path, as the implementer's log
documents — no venv exists in a fresh worktree):
- `ruff format --check src tests tools` — pass
- `ruff check src tests tools` — pass
- `mypy --strict src` (from inside the subproject) — pass, 11 files
- `mypy --strict tools` — pass, 1 file
- `pytest tests -q` — **133 passed** (matches implementer's reported count)
- `node --test tests/js/*.test.mjs` — **258 passed** (matches implementer's reported count)
- `.claude/scripts/fast-tests.sh raster-chart-viewer` — fails cleanly at the smoke step, no venv in
  this fresh worktree (same environment gap the implementer's log documents, not a code defect)

**Thread-safety stress test (not just a read)**: per reviewer memory
`feedback_reproduce_thread_safety_claims_dont_just_read_them.md`, wrote a standalone script
(16 threads x 400 iterations, hammering `SheetStore.create_draft`/`add_marks`/`publish`/`bin`/
`list_since` directly, including hitting and recovering from the `too_many_sheets` cap) rather than
trusting the "every method holds the lock for its whole duration" read. Result: zero exceptions
other than the expected 429 at the cap, zero sheets missing from the persisted file, file parses
clean after every write. `SheetStore`'s one-lock-per-store design holds up under real concurrent
load — this is the correct fix for the recurring `ThreadingHTTPServer`-plus-shared-state defect
class this project has hit 6+ times before (`dod/project_recurring_threadinghttpserver_shared_state_race.md`);
here it was designed in from the start, not bolted on after a Reviewer-found crash.

**Manual verification of the undocumented-by-test refit/fallback path** (see Required Fix 1): wrote
a probe script constructing a `SheetStore`, publishing a mark under fit A, then reloading the same
state file under two different fits (one that puts the point off-chart, one that keeps it on-chart
at a different scale). Confirmed `_mark_from_disk`'s documented behaviour — recompute under the new
fit when possible, fall back to the originally-stored px only when the point is off-chart under the
newly loaded fit — works exactly as the module docstring claims. The logic is correct; it is simply
untested.

### Required Fixes

- **`sheets.py`'s reload-time recompute/fallback logic (`_mark_from_disk`'s `recompute_point`/
  `recompute_size`, lines ~689-802) has zero automated test coverage.** This is not incidental
  code — the module's own docstring calls it out as a deliberate design choice ("falling back to
  the stored px only if that recompute fails... a mark is never silently dropped for it"), and
  `plans/hq-chart-layers/plan.md`'s "Fit provenance on every sheet" section is explicit that a
  later refit should re-derive px from the caller's original x/z rather than trust stale pixels.
  `test_persistence_across_restart` (both the `test_sheets.py` and `test_server.py` versions)
  reloads with the *same* `ChartFit` object/file every time, so the recompute always trivially
  succeeds and the fallback branch is never exercised by any test in the suite. I confirmed by hand
  (see above) that the logic is correct today, but it is exactly the kind of branch that silently
  regresses the next time someone touches this file, with no test to catch it — and Stage 2,
  whenever it lands, is the first time this path will matter for real (a refit changing `fit_id`
  while old sheets are still on disk). Add at least two cases to `test_sheets.py`: (1) reload with a
  fit whose valid region excludes a previously-stored mark's x/z — assert the mark survives with
  its *original* px unchanged; (2) reload with a fit that still covers the point but at a different
  scale — assert the px is recomputed (not the stale value). Cheap to add (the probe script used for
  this review is a adaptable starting point) and closes a real coverage gap on provenance-sensitive
  code, not a style nit.

### Optional Refinements

- `add_marks` parses and bounds-checks the entire batch while holding `SheetStore`'s lock
  (`sheets.py`, `add_marks`). For a 500-mark/5000-point batch this blocks every other request
  against that terrain's store for the parse duration — likely fine given that batches are
  desk-side, not flight-time, traffic (plan: "a send happens at the desk before flight"), but worth
  a one-line note if a future caller ever sends large batches from a latency-sensitive path.
  (Optional: no evidence this is a real problem yet, and moving validation outside the lock would
  reopen the exact atomicity question the lock exists to close.)
- `hq-sheets.js`'s `POLL_INTERVAL_MS` and `sheets.py`'s bounds constants are plain module literals
  with a `#:`/comment note that they'd want the tuning mechanism if one existed outside body-layer —
  correctly flagged as "noted here, not improvised" per the plan and root `CLAUDE.md`. No action
  needed; recording here only so a future body-layer-wide tuning expansion has a ready list.

### Checklist evidence (beyond the above)

- **Atomic batches / never a partial draw**: `add_marks` validates every mark into a local list
  before extending `sheet.marks`; `test_marks_atomic_batch_nothing_stored_on_failure` and
  `test_add_marks_batch_is_atomic` both confirm a bad mark in a batch stores none of it.
- **NaN/Infinity**: `_is_finite_number`/`math.isfinite` checked at every parse point in `sheets.py`
  and `chartfit.py`; the server's `_reject_json_constants` refuses the non-standard `NaN`/
  `Infinity` JSON tokens at parse time (never reaching a value that already slipped past
  `isfinite`); `test_marks_nan_in_json_is_400`/`test_marks_infinity_in_json_is_400` cover the wire
  path, `test_load_fit_rejects_non_finite_number` covers the fit-file path.
- **Never drawing in the wrong place**: off-chart points are refused (422 `invalid_mark`, "point is
  off-chart"), never clamped to an edge; `_sheet_store_for_terrain`/`_build_sheet_stores` ensure a
  terrain with no `32m` fit gets no store at all, so every HQ route 409s `terrain_not_fitted` for it
  (`test_create_sheet_unfitted_terrain_returns_409`).
- **Persistence/atomic writes**: `_persist` writes to a `.tmp` sibling then `os.replace`s over the
  real path — a crash mid-write cannot leave a torn file for the next `_load` to trust.
  `test_persistence_across_restart` (both files) confirms a full restart round-trip.
  `_load`/`_sheet_from_disk`/`_mark_from_disk` are defensive throughout: a malformed file, a
  malformed sheet, or a malformed mark is skipped rather than raising, so one bad record can never
  take the whole store down.
- **Concurrent requests (server threading)**: see the stress-test paragraph above. Every
  `SheetStore` public method holds its lock for its entire body including persistence; a read
  (`list_since`) and a write never interleave.
- **Poll/merge correctness across tabs/reloads**: `hqSeen` is checked before inserting
  (`mergeSheets`), never cleared by `deleteLayer`/bin, so a binned-then-reopened tab cannot have a
  sheet resurface; `sinceRevision` is only advanced on a successful, non-deferred merge, so a
  dropped/deferred poll re-fetches the same full list next tick rather than silently skipping it.
  Confirmed in both `hq-sheets.test.mjs` and by reading `applyResult`.
- **A merge during an active stroke**: `applyResult` checks `drawingController.hasActiveStroke()`
  before taking the store and leaves `sinceRevision` unchanged when deferring — JS's single-threaded
  execution model means no stroke can start between the fetch resolving and `applyResult` running,
  so this is race-free by construction, not just by convention.
- **Eraser/undo semantics on HQ ink**: `drawHqMarks` is called before the strokes loop in *both*
  `drawLayer` branches (plain and eraser-composited onto `layerCtx`), so an eraser stroke
  (`destination-out`) erases HQ ink exactly like pen ink; `undoStroke`/`clearStrokes` only ever touch
  `layer.strokes`, never `layer.hq`. Both call sites read and confirmed directly; tests exist for
  the pure-core half (undo/clear not touching `hq.marks`), with the actual canvas paint order
  confirmed by code reading per this subproject's existing convention of not unit-testing canvas
  draw order.
- **sessionStorage round trip**: `parseStore`/`serializeStore` carry `hq`/`hqSeen` through; the real
  bug found during implementation (a camelCase rename on the way in with no matching rename on the
  way out, which would have silently dropped every HQ mark's size on reload) was caught by exactly
  this round-trip test and fixed by keeping the wire's own snake_case names end to end — verified by
  reading the fix and the passing test.
- **The page sees chart px only; the caller never gets px**: `_handle_create_sheet`'s response is
  `{sheet_id, state, fit}` (fit summary only — confidence/accept_median_m/accept_max_m, no
  coordinates); `_handle_add_marks`'s response is `{marks_total}` only. No px, no x/z, ever returned
  to the caller. Confirmed by reading every response-building call site in `server.py`.
- **Input hardening of the HTTP handler**: `Content-Length` is validated as present and an integer,
  bounded `[0, BODY_MAX_BYTES]` before any read; an over-cap body within a drain ceiling is read and
  discarded (so the caller sees the 400 body rather than a bare connection reset), past the drain
  ceiling the connection is simply closed rather than drained unboundedly. Path parsing is
  regex-group-based (`[^/]+` segments), the same style as the pre-existing tile/tier routes; no
  string concatenation into a filesystem path for any `/api/` route (only `_serve_static` touches
  the filesystem, and that is pre-existing, already-tested path-traversal-safe code this diff did
  not change).
- **LAN-only**: `DEFAULT_HOST = "0.0.0.0"`, no auth on any `/api/v1` route — unchanged posture,
  consistent with `aircraft-layer`/`body-layer`'s existing LAN-only stance; not a new concern this
  diff introduces.
- **Axis naming**: `api_point_to_xz` is the one renaming point; pinned against the real Latakia
  beacon (`world-model/src/dcs_data/beacons.py`'s own docstring value, `x=43058.035156,
  z=5704.970703`) both at the unit level (`test_sheets.py`) and end-to-end through the live HTTP
  route (`test_server.py::test_api_point_to_xz_pinned_with_real_beacon`). Confirmed the numbers
  match the beacon file directly, not just trusted the test's own claim.
- **Co-moving fields**: walked the plan's table against the code. `Sheet.state` transitions
  (draft -> published -> binned) each correctly gate on the prior state and bump+persist the
  revision; `layer.hq`/`store.hqSeen` are written together inside `mergeSheets` before
  `finishHqMerge` calls `saveStrokes()` once, so they are always persisted in the same write;
  `parseStore`'s fresh per-layer construction includes `hq: parseHqField(raw.hq)` (the exact
  construction site the plan calls out as the "will silently drop `hq` unless changed" risk);
  `deleteLayer`'s fresh replacement layer uses `makeLayer` with no third argument, defaulting `hq`
  to `null` correctly, and never touches `hqSeen` (matching "bin: hqSeen still contains sheetId,
  never removed").
- **No omniscience / module boundary**: the runtime (`chartfit.py`/`sheets.py`/`server.py`) imports
  neither `pyproj` nor `dcs_coords`, matching the plan's explicit "the runtime viewer does not
  import the shared library" decision — confirmed by reading every import line in all three files.
- **Scope**: no code beyond what Stages 3/4 call for. Stage 2 (the real Syria fit) is correctly
  absent; every test uses a synthetic `ChartFit`, and a terrain with no fit file answers
  409 `terrain_not_fitted`, exactly as the plan specifies for this stage.

### Verdict
APPROVED WITH MINOR FIXES

The one required fix (test coverage for the reload-time recompute/fallback branch) is small, cheap,
and does not touch production code — it closes a real gap in a provenance-sensitive path that
currently works correctly (verified by hand) but has no automated guard. Nothing else found rises
above optional. Thread safety, atomicity, bounds/NaN handling, persistence, cross-tab poll/merge
correctness, and the eraser/undo/sessionStorage semantics were all independently verified (by
stress test, by hand-probing, or by reading every call site named in the brief) rather than taken on
the implementation log's word.

### Review Confidence
Full read of Stage 3 and Stage 4 source and tests, plus two independent empirical probes (a
concurrency stress test against the real `SheetStore`, and a hand-verification of the
reload/refit fallback path) beyond reading alone.
