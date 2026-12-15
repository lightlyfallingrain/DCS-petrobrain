### Implementation Summary

Implemented Stages 1–4 of `plans/kneeboard-sync/plan.md` in `raster-chart-viewer/` only
(mission-interpreter's Stage 5 and the manual Stage 6 acceptance are out of this pass's scope, per
dispatch). Three commits on `impl/rc5-kneeboard-sync`:

- `e5618407` — Stage 2 (`MissionLayerStore` + `ops`/`layers` routes) and most of Stage 4's
  server-side sheets re-keying.
- `fa435fc6` — Stage 4's `send_test_sheet.py --mission`.
- `a004f928` — Stage 1 (stroke ids, localStorage), Stage 3 (mission-mode sync wiring), the rest of
  Stage 4 (`hq-sheets.js` gating/repointing), and the `CLAUDE.md` doc update.

### Files Changed

- `raster-chart-viewer/src/raster_chart_viewer/mission_layers.py` (new) — `MissionLayerStore`:
  one per mission short key, lock-guarded, atomic-write, lazily created on disk only by a
  *successful* `apply_ops` batch. Op vocabulary mirrors `drawing.js`'s own pure-core mutations
  (`add_layer`/`delete_layer`/`rename_layer`/`move_layer`/`set_layer_visible`/`add_stroke`/
  `delete_stroke`); bounds per the plan's first cuts (`MAX_OPS_PER_BATCH=200`,
  `MAX_LAYERS_PER_MISSION=50`, `MAX_STROKES_PER_LAYER=2000`, `MAX_POINTS_PER_STROKE=5000`,
  `OPS_BODY_MAX_BYTES=512KiB`); every float is `math.isfinite`-checked at the boundary.
- `raster-chart-viewer/src/raster_chart_viewer/server.py` — new routes `POST/GET
  /api/v1/missions/<key>/ops` and `/layers`; `sheets.py`'s routes re-keyed from
  `/api/v1/terrains/<terrain>/sheets` to `/api/v1/missions/<key>/sheets` with `terrain` moved into
  the POST body (consulted only the first time a key gets a sheet); `_build_sheet_stores` rewritten
  to restart-scan `hq-sheets-*.json` by mission key, reading each file's own `terrain` field to
  resolve the fit; a malformed key is `400` on every route, never 404.
- `raster-chart-viewer/src/raster_chart_viewer/sheets.py` — `SheetStore.__init__` gains a `key`
  parameter (kept alongside `terrain`, which stays a stored field for the fit lookup). Deliberately
  does **not** validate the key's format inside the store itself — see Notable Discoveries.
- `raster-chart-viewer/tools/send_test_sheet.py` — `--mission <12-hex key>` (required, validated
  client-side); `--terrain` still picks the fit.
- `raster-chart-viewer/static/drawing.js` — Stage 1: `beginStroke` mints a stable `"S<n>"` id,
  scoped per layer like `nextLayerId`; `parseStrokeList` backfills/dedupes a missing or colliding
  id rather than dropping the stroke; `deleteStroke(store, layerId, strokeId)` added; standalone
  persistence moved from `sessionStorage` to `localStorage`. Stage 3: `applyOpLocally(store, op)`
  and `applyMissionSnapshot(store, document)` (pure core, mirror `mission_layers.py`'s dispatch);
  `createController` gains `options.missionKey`, a ~1.5 s poll loop (`bootstrapMission`/
  `pollMission`), and every layer/stroke mutation (`addLayer`/`renameLayer`/`moveLayer`/
  `deleteLayer`/`setLayerVisible`/stroke completion/`undoLastStroke`) now also sends the matching
  op when in mission mode. Implements the main-loop amendment: `maybeApplyDeferredMissionSnapshot`
  defers a snapshot past an in-progress stroke (applied at `onRelease`/`endExternalStroke`), and
  `applyMissionSnapshotNow` replays `state.missionPending` on top of every applied snapshot so a
  snapshot that predates this device's own just-sent op never makes it visibly vanish.
- `raster-chart-viewer/static/hq-sheets.js` — Stage 4: poll re-keyed from `currentTerrain` to a
  fixed `missionKey` option; gated off entirely (`enabled` never becomes true) when no mission key
  is set, since an HQ sheet is Mission Interpreter content with no meaning in standalone mode.
- `raster-chart-viewer/static/index.html` — reads `?mission=` once; a value that is not 12
  lowercase hex characters falls back silently to standalone mode with a `console.warn` (U2);
  passes `missionKey` into both `drawingController` and `hqSheetsController`.
- `raster-chart-viewer/CLAUDE.md` — Structure and API sections updated for the mission-keyed
  routes, the new `mission_layers.py` module, and the three JS modules' mission-mode behaviour.
- Tests: `tests/test_mission_layers.py` (new, 38 cases), `tests/test_sheets.py` (constructor
  signature), `tests/test_server.py` (sheets routes re-keyed; 8 new cases for the ops/layers
  routes — batch atomicity, bounds, 422/400, revision bump, restart-survival, unseen-key GET),
  `tests/js/drawing.test.mjs` (id fixtures updated; 17 new cases for stroke ids,
  `deleteStroke`, `applyOpLocally` per op kind, `applyMissionSnapshot`).

### Tests Added

- `test_mission_layers.py` — construction/bootstrap, batch atomicity (one bad op stores none),
  every op kind's success/validation-failure path, `snapshot_since`, persistence across a fresh
  `MissionLayerStore` instance, load drops malformed layers/strokes.
- `test_server.py`: `test_create_sheet_second_create_ignores_a_different_terrain_field`,
  `test_get_mission_layers_unseen_key_returns_fresh_document`,
  `test_get_mission_layers_invalid_key_is_400`, `test_mission_ops_add_stroke_then_poll`,
  `test_mission_ops_invalid_op_returns_422_with_index_and_persists_nothing`,
  `test_mission_ops_invalid_key_is_400`, `test_mission_ops_nan_point_is_400`,
  `test_mission_ops_body_over_cap_is_400`, `test_mission_ops_disabled_without_state_dir_is_404`,
  `test_mission_layers_persist_across_server_restart`.
- `drawing.test.mjs`: id minting/scoping/reuse, `parseStrokeList` id backfill/dedup, `deleteStroke`
  success/failure, `applyOpLocally` for every op kind (including duplicate-id idempotency and
  sane-values rejections), `applyMissionSnapshot` (replace, HQ-layer preservation, activeLayerId
  fallback, malformed-input no-op).

### Checks

raster-chart-viewer/ (the only subproject touched):
- `ruff format --check`: pass (68 files already formatted)
- `ruff check`: pass (All checks passed!)
- `mypy src` (run from inside the subproject): pass (Success: no issues found in 15 source files)
- `pytest tests -q`: pass (444 passed, 2 skipped)
- `.claude/scripts/fast-tests.sh raster-chart-viewer`: pass (356 passed)
- `node --test tests/js/*.test.mjs`: pass (342 passed)
- `node --check` on every changed `.js` file and `index.html`'s inline `<script>`: pass

### Notable Discoveries / Deviations

- **No validation of the mission-key format inside `MissionLayerStore.__init__`/
  `SheetStore.__init__` themselves.** Both stores trust the caller (`server.py`'s route handlers,
  which validate with `is_valid_mission_key`/a 400 before ever building a path) — mirroring how
  `server.py` already behaved before this change. Kept test fixtures free to use short, readable
  keys (`"Syria"`, `"aaaaaaaaaaaa"`) without format friction, and the plan's own requirement ("key
  validated... before it ever names a file") is satisfied at the one place a key actually becomes
  a path.
- **A later `create_draft` for an already-existing mission key ignores that request's own
  `terrain` field.** The plan's Decisions say a mission is always exactly one terrain; I read this
  as licensing "first write wins" for which terrain/fit a key's `SheetStore` is built against.
  Covered by `test_create_sheet_second_create_ignores_a_different_terrain_field`.
- **`mypy`'s `Any | None` narrowing from a bare `dict.get(key)`** needed a `_finite_float` helper
  in `mission_layers.py` rather than calling `_is_finite_number` then `float()` on the same still-
  `Any`-typed value — same trap as `sheets.py`'s existing code, now mirrored rather than
  rediscovered.
- **Stroke/layer ids are reused after a delete, by design** (matches `nextLayerId`'s own documented
  convention, "ids are internal, nothing outside the store refers to a deleted one") — not a
  forever-incrementing counter. My first draft of the id-uniqueness test assumed otherwise and had
  to be corrected to match the existing convention, not the other way round.
- **Clear button**: there is none in the current UI (removed per L5, "deleting layer does its
  function") — Stage 3 therefore has no "send N delete_stroke ops for a cleared layer" path to
  build; `clearStrokes` stays an untouched, tested-but-unwired pure-core function.
- **Undo's local removal now always goes through `deleteStroke` (by id)**, in both standalone and
  mission mode, rather than only in mission mode — identical observable behaviour in standalone
  mode (it still removes the active layer's own last stroke), and it is what lets mission mode
  send a `delete_stroke` op without a second code path.
- **Known, accepted limitation in `applyMissionSnapshot`**: two devices independently minting the
  same `"L<n>"` id (one for a local HQ-merge, one for a synced ops layer) is not arbitrated — the
  plan's own sync model explicitly licenses "last-writer-wins... sequential use in practice" and
  has no merge machinery; documented in the function's own comment rather than solved.
- **Process note, not a plan deviation**: the first two commits of this pass (`e5618407`,
  `fa435fc6`) were made before I started including this session's attribution lines in every
  commit message; every commit from the third onward has them. Per the git-safety rules I did not
  amend the earlier two to add them.
- **Not automated** (per dispatch, correctly out of scope): Stage 2's own acceptance note ("one
  manual `send_test_sheet.py --mission <key> --terrain Syria` check against a running server") and
  Stage 3's two-tab manual acceptance. Both are `#needs-flight`-style checks for whoever takes this
  to live acceptance; Stage 6 (manual acceptance overall) was explicitly out of scope for this
  dispatch.
- Confirmed via `.claude/scripts/mint-id.sh`-equivalent reasoning not needed here: the plan's own
  test-impact list (`tests/test_mission_layers.py`, `test_sheets.py`, `test_server.py`,
  `drawing.test.mjs`) matched exactly what a `grep` for `SheetStore`/`mission_layers`/`drawing.js`
  across `tests/` and `tests/js/` turned up — no module the plan did not name was touched by this
  change (the two other grep hits, `test_chartfit.py` and `chart-tools.test.mjs`, were incidental
  comment mentions, not real coupling).

### Review fixes (`plans/kneeboard-sync/review.md`, NEEDS REVISION round), 2026-12-15

Confirmed against the review's own test-impact claim before starting: `grep -n
"missionPending\|missionDeferredSnapshot\|onMissionSnapshot" tests/js/drawing.test.mjs` returned
nothing, same as the review found — the two amendment rules genuinely had zero coverage, and no
other test file referenced them either.

**Required Fix 1 (ordering + silent-loss warning).** `static/drawing.js`:
- New `makeSequentialQueue()` (pure core, module level, exported on `core`) — a tiny FIFO promise
  queue: `enqueue(task)` never starts `task` until every earlier enqueued task's own promise has
  settled. `createController` keeps one instance per controller (`enqueueMissionOp`) and
  `sendMissionOps` now enqueues its fetch through it instead of firing it unawaited. Because
  `server.py`'s `_handle_post_mission_ops` applies and persists a batch synchronously before
  responding, waiting for one response before sending the next is sufficient to guarantee
  *arrival* order at the server, not merely send order — this fully closes the race the review
  described (an in-flight `delete_stroke` on the about-to-be-reused highest id, raced by an
  in-flight `add_stroke` reusing that exact id) for a single device, with no server-side change.
- `sendMissionOps` now also `console.warn`s on a dropped batch, both when the server rejects it
  (`!resp.ok`) and on a network error (`.catch`) — the review's "at least a console warning"
  requirement. The drop-without-retry behaviour itself is unchanged (plan Decisions: "sequential
  use in practice" licenses this; the next poll reconciles).

**Decision: did not implement monotonic (never-reused) stroke/layer ids as a second line of
defence.** Considered per the review's own suggestion, decided against, for three reasons:
1. The ordering fix above already closes the *actual* reachable hazard the review raised — a
   single device's own undo-then-redraw. Monotonic ids would be a second defence against a race
   that no longer exists for that case.
2. It would not meaningfully close the *already-accepted* residual two-device risk either: a
   client-side "max-ever-seen" counter is itself a value each device would cache locally, so two
   devices offline-then-reconnecting from the same stale snapshot would still mint colliding ids
   from their own stale counters — the only way to truly prevent that is server-minted ids, which
   the plan's own Decisions already considered and rejected for this iteration ("avoids a
   two-phase optimistic-apply-then-remap dance on the client").
3. It is not cheap: it would require a counter field in both the client's `localStorage`-persisted
   store shape and the server's `mission-layers-<key>.json` document shape, plus a defined
   behaviour for a store/document written before this change (no such field present). The review
   itself only asked for this "if cheap and it doesn't break the existing stored-data shape" —
   neither held once reason 2 is accounted for, so the cost bought nothing reason 1 didn't already
   cover.

If the user wants stronger id-collision protection later, the plan's own fallback (server-minted
ids) is the one to reach for, not a client-side counter.

**Required Fix 2 (test coverage for the two amendment rules).** `static/drawing.js`: extracted the
branch logic of `onMissionSnapshot` into `decideMissionSnapshotAction(doc, lastRevision,
strokeInProgress)` (pure, returns one of `"ignore"`/`"revisionOnly"`/`"defer"`/`"apply"`) and the
replace-then-replay logic of `applyMissionSnapshotNow` into `applyMissionSnapshotAndReplay(store,
doc, pendingBatches)` (pure, mutates `store`) — both module-level, both exported on `core`, both
reachable from `node --test` with no DOM/fetch, mirroring how `applyOpLocally`/
`applyMissionSnapshot` already are. `onMissionSnapshot`/`applyMissionSnapshotNow` themselves stay
inside `createController` (DOM-gated) as thin wrappers over these, so their own behaviour is
unchanged — confirmed by running the full existing suite (no existing test needed to change).
`tests/js/drawing.test.mjs` gained:
- 5 cases for `decideMissionSnapshotAction`: malformed/non-finite-revision input, a regressive
  revision (sane values: never regress), `"revisionOnly"` on a layers-less valid doc, `"defer"`
  while a gesture is in progress, `"apply"` otherwise.
- 3 cases for `applyMissionSnapshotAndReplay`: pending batches replay in order on top of the
  snapshot; a snapshot that predates this device's own pending op never makes that op's stroke
  disappear (the actual amendment rule, not just the mechanism); an empty/absent pending list is a
  no-op.
- 2 cases for `makeSequentialQueue` (fix 1's own ordering test, requested separately): a later
  task is never *started* before an earlier one's promise settles (proven with a 10ms `setTimeout`
  on the first task and a synchronous assertion inside the second that the first had already
  settled by the time it ran); a rejecting task neither stalls nor is skipped by a later one.

**Counterfactual run** (per this role's own standing practice): temporarily forced
`decideMissionSnapshotAction`'s `"defer"` branch to `if (false)`, confirmed
`node --test tests/js/drawing.test.mjs` went red on exactly
`decideMissionSnapshotAction: amendment -- a valid doc is deferred...` and nothing else, then
restored the file and re-ran clean (111/111). *(Mid-restore, a blocked `git checkout --
<file>` call — correctly refused by this environment's dirty-path guard — ended up reverting the
whole file to the pre-review-fix `HEAD`, including every Fix 1/2 change already made; caught
immediately by `git status`/`grep` for the new function names coming up empty, and the full set of
edits above was reapplied from scratch and re-verified. No data was lost past that point; flagging
it here only because it is the kind of thing a reader re-deriving "why does this diff look
identical to an earlier description" would otherwise have to puzzle out from reflog.)*

**Optional refinements applied:**
- `sheets.py`'s `SheetStore.__init__` and `mission_layers.py`'s `MissionLayerStore.__init__` both
  gained a one-line comment on their own `self._key` explaining it is intentionally kept (not dead
  code) for a future log/debug need, since the caller already has the key to hand. `mission_layers.py`
  has the identical pattern the review flagged only in `sheets.py`; fixed both for consistency
  rather than leaving the sibling module with the same open question.
- `tests/test_server.py` gained `test_list_sheets_invalid_key_is_400` and
  `test_create_sheet_invalid_key_is_400`, mirroring `test_get_mission_layers_invalid_key_is_400`/
  `test_mission_ops_invalid_key_is_400` — parity confirmed by reading `_handle_list_sheets`/
  `_handle_create_sheet` in `server.py`, both of which already ran the same `is_valid_mission_key`
  guard before this fix; only the test was missing, not the behaviour.
- `plans/kneeboard-sync/plan.md`'s "Risks & Unknowns" wording for client-minted-id collision
  corrected: the original text said a colliding id's later op "simply overwrites" the earlier
  one's content (ordinary LWW) for every op kind. Reading `mission_layers.py`'s `_apply_*`
  handlers: `add_layer`/`add_stroke` actually *reject* a colliding id with 422 (they raise before
  ever touching existing content); `delete_layer`/`rename_layer`/`move_layer`/
  `set_layer_visible`/`delete_stroke` do match by id alone with no version check, so those five
  genuinely can act on another device's independently-minted content under the same id — the
  corrected wording names which is which, and separates the two-device risk this section is
  actually about from the single-device race Fix 1 closed (which the old wording could be
  misread as having already priced in).

### Checks (review-fix round)

raster-chart-viewer/ (the only subproject touched):
- `ruff format --check`: pass (68 files already formatted)
- `ruff check`: pass (All checks passed!)
- `mypy src` (run from inside the subproject): pass (Success: no issues found in 15 source files)
- `pytest tests -q`: pass (446 passed, 2 skipped — +2 over the prior round's 444, matching the two
  new sheets-route tests; the two new malformed-key tests confirmed individually by name, not just
  by count)
- `node --test tests/js/*.test.mjs`: pass (352 passed — +10 over the prior round's 342, matching
  the 5+3+2 new cases)
- `node --check` on every changed `.js`/`.mjs` file: pass

### Review fixes (`plans/kneeboard-sync/review.md`, Re-review round, Required Fix 1), 2026-12-15

**Required Fix 1 (bound `sendMissionOps`'s fetch to a fixed lifetime).** The round-1 ordering fix
(`makeSequentialQueue`) closed the original race but, as the re-review pointed out, turned an
unbounded hung `fetch()` into an unbounded head-of-line block on every later batch from the same
device — nothing in `drawing.js` set a timeout on `fetch` anywhere (confirmed by the same `grep`
the review ran, before changing anything: `grep -n "AbortController\|signal:\|timeout"
static/*.js` — nothing).

`static/drawing.js`:
- New `fetchWithTimeout(fetchImpl, url, options, timeoutMs)` (pure core, module level, exported on
  `core`, placed right after `makeSequentialQueue` since the two now compose) — races the injected
  `fetchImpl` call against a `setTimeout`; on timeout it `abort()`s an `AbortController` (when the
  runtime has one) and rejects, instead of leaving the promise open. `fetchImpl` is injected so
  this is testable with a never-resolving fake and a short timeout, with no DOM and no real
  network wait.
- New `MISSION_OPS_FETCH_TIMEOUT_MS = 5000` (module-level literal, comment names its source: RC-B9's
  own recommended server-side read timeout, "a few seconds is ample" — stated as a first cut since
  RC-B9 itself has no server-side fix yet). Outside body-layer there is no tuning-constant loader
  (root `CLAUDE.md`), so this stays a plain literal with its source named in the comment rather than
  going through a mechanism that doesn't exist here; flagging per that rule that it is
  behaviour-affecting (it bounds how long a stroke/undo/layer-op can sit unsent) and would want the
  mechanism if this subproject grows one.
- `sendMissionOps`'s enqueued task now calls `fetchWithTimeout(fetch, missionOpsUrl(), {...},
  MISSION_OPS_FETCH_TIMEOUT_MS)` instead of a bare `fetch(...)`. A timeout rejection falls into the
  exact same `.catch()` the round-1 fix already added (warn-and-drop, not retried) — no new failure
  path, just a bound on how long the existing network-error path can take to fire. Updated the one
  comment standing right next to this call (`sendMissionOps`'s own doc comment, "A failed POST...")
  to name the timeout as a third cause of a dropped batch, alongside the network error and server
  rejection it already named (CLAUDE.md, "Prune the comment you are standing next to" — this is the
  trigger-is-the-code case, not a sweep).

`tests/js/drawing.test.mjs` gained 4 cases, placed after the `makeSequentialQueue` tests under a
new "RC-5 review round 2, required fix 1" heading:
- `fetchWithTimeout` rejects once the timeout elapses on a fetch that never settles.
- `fetchWithTimeout` passes through a result that settles before the timeout (resolve case).
- `fetchWithTimeout` passes through an error that arrives before the timeout (reject case).
- `fetchWithTimeout` composed with `makeSequentialQueue`: a hung first task times out and the
  second queued task still starts and completes — the actual regression named in the re-review,
  reproduced and closed in one test.

**Counterfactual run** (this role's own standing practice, since the new tests are all
negative-space — "the queue is not stalled", "the promise does not hang forever"): temporarily
replaced `fetchWithTimeout`'s body with `return fetchImpl(url, options);` (no timer, no abort —
the pre-fix behaviour). `node --test tests/js/drawing.test.mjs` then failed all 4 new tests with
`error: 'Promise resolution is still pending but the event loop has already resolved'` —
exactly the hang the fix exists to prevent, for the stated reason, and nothing else in the suite
was affected. Restored the file by hand (not `git checkout --`, per this round's own near-miss
above) and confirmed the restored file's `shasum` matched the pre-perturbation one before re-running
the full suite clean.

### Checks (re-review Required Fix 1 round)

raster-chart-viewer/ (the only subproject touched):
- `ruff format --check`: pass (68 files already formatted) — sanity only, no Python changed
- `ruff check`: pass (All checks passed!) — sanity only, no Python changed
- `mypy src` (run from inside the subproject): pass (Success: no issues found in 15 source files)
  — sanity only, no Python changed
- `pytest tests -q`: pass (446 passed, 2 skipped — unchanged, no Python changed)
- `node --test tests/js/*.test.mjs`: pass (356 passed — +4 over the re-review's confirmed 352,
  matching the 4 new `fetchWithTimeout` cases; all 4 confirmed individually by name in `-v`-style
  output, not just by count)
- `node --check` on every changed `.js`/`.mjs` file (`static/drawing.js`): pass

### RC-B14 fix (Security change request, 2026-12-15)

**Disagreement between the two reviews, resolved by measuring.** Security's narrative blamed the
per-write deep copy (`_copy_layer` over every layer); Performance had already measured that copy
at ~3 ms and the two serialization steps (`to_wire()` ~154 ms, `json.dumps` ~216 ms at ~380k
points) as the real dominant cost. Both are real and both needed fixing — fixing only the copy (as
Security's own "Recommended fix" literally says) would have left the larger cost untouched;
Performance's own mitigation sketch ("cache each layer's own serialized wire representation") is
what actually closes the gap. `mission_layers.py`:

1. **Copy only the layer(s) a batch's ops name** (`_copy_layer_if_targeted`, called once per `raw_op`
   before `_apply_one_op`, keyed by that op's own `layerId`; `copied_ids` bounds it to at most once
   per distinct layer per batch). `apply_ops` now builds `working` as a shallow `list(self._layers)`
   instead of `[_copy_layer(layer) for layer in self._layers]`. The batch's existing
   try-then-commit atomicity is unchanged: a failed batch's mutations live only in the discarded
   `working` list, never reach `self._layers`, and the layer(s) copied into `working` are always
   fresh objects (`_copy_layer` never carries over a cache).
2. **Cache each layer's own serialized JSON text.** `Layer` gained `wire_json()` — `json.dumps(self.to_wire())`,
   computed once and cached on the object (`_wire_json`, `init=False`/`compare=False`/`repr=False`,
   so it is not part of the dataclass's own equality or the wire shape). The cache is invalidated
   "for free": a `Layer(...)` constructor call (including inside `_copy_layer`) always starts
   uncached, and copy-on-write (1) only ever replaces a layer's identity when its content changes
   — so an untouched layer's cached text survives across every write and poll until it is next
   named by a batch.
3. **Assemble the whole document's JSON by joining cached per-layer text**, not by re-running
   `json.dumps` over the whole nested structure. New module function `_document_json(revision,
   layers)`: `', '.join(layer.wire_json() for layer in layers)` wrapped in the same
   `'{"revision": ..., "layers": [...]}'` literal `json.dumps` would produce for the equivalent
   dict — verified byte-identical (`test_document_json_matches_json_dumps`, and directly in
   Python: `json.dumps(d) == manual_assembly` for a two-layer, eraser-stroke document). `_persist`
   now writes `_document_json(self._revision, self._layers)` instead of
   `json.dumps({"revision": ..., "layers": [l.to_wire() for l in self._layers]})` — same bytes to
   disk, cheaper to produce.
4. **The GET poll gets the same treatment.** New `MissionLayerStore.snapshot_since_json(since)` —
   same contract as the existing `snapshot_since` (kept, dict-returning, used by tests and as the
   pure/testable form) but pre-serialized, using `_document_json` for the changed-document case.
   `server.py`'s `_handle_get_mission_layers` now calls it and writes the result through a new
   `_respond_json_raw(status, json_text)` (same wire shape as `_respond_json`, skips the second
   `json.dumps` pass). This is the half of `[[RC-B14]]`'s cost Performance's own review separately
   flagged ("151 ms serialize" on a full-doc poll) that Security's narrower fix would not have
   touched.

**File format and wire shape: unchanged, verified, not merely argued.**
`test_document_json_matches_json_dumps` and `test_persisted_file_bytes_equal_document_json` both
assert equality against a plain `json.dumps` of the equivalent structure, so a future change to
either assembly path that silently diverges (e.g. a different key order or separator) fails these
tests rather than corrupting a stored mission document or a client's parse.

**Counterfactual run** (this role's own standing practice, since several of the new assertions are
negative-space — "the cache is reused", "the unrelated layer is untouched"): temporarily made
`_copy_layer_if_targeted` copy every layer in `working` unconditionally (the pre-fix behaviour,
reconstructed) — `test_apply_ops_leaves_unrelated_layer_object_and_cache_untouched` and
`test_apply_ops_changed_layer_is_what_get_and_disk_return_unrelated_unchanged` went red exactly on
the `is`-identity assertions (an unrelated layer was no longer the same object), nothing else;
`test_apply_ops_rejected_batch_changes_nothing_including_cache` stayed green, correctly, since that
test's own discriminator is atomicity-on-failure, not copy scope. Separately, changed
`_document_json`'s join separator from `", "` to `","` — `test_document_json_matches_json_dumps`
went red on exactly the character the separator controls. Restored both by hand and confirmed
`shasum src/raster_chart_viewer/mission_layers.py` matched the pre-perturbation hash before
re-running the suite clean.

#### Measurement

Script (not committed — a one-off benchmark, not a testing aid kept for reuse; command and full
source below for reproducibility):

```
raster-chart-viewer/.venv/bin/python -I /tmp/.../bench_rc_b14.py
```

Method: for each scale, build a `MissionLayerStore` with one heavy layer (direct list
construction, bypassing `apply_ops`'s own per-op overhead so building the fixture doesn't itself
pay the cost under test), call `_persist()` once to establish the on-disk file, then measure:
- **BEFORE** — the old cost, reconstructed from the exact same building blocks the old code called
  unconditionally over every layer (`_copy_layer` is unchanged; `Layer.to_wire()` is unchanged):
  `[_copy_layer(l) for l in store._layers]` then `json.dumps({"revision": ..., "layers": [l.to_wire()
  for l in working]})`, timed as one unit.
- **AFTER** — one real `store.apply_ops([op])` call naming a *different*, empty, untouched sibling
  layer, matching Security's own reproduction methodology exactly (median of 15 trials, since disk
  `os.replace` time is noisy on this filesystem).

| scale | before | after (median of 15) | speedup |
|---|---|---|---|
| 2,000 strokes x 200 points = 400k pts (Security's own reproduction scale) | 235.9 ms | 21.3 ms | ~11x |
| 300 strokes x ~1,267 points ≈ 380k pts (Performance's table) | 222.7 ms | 21.2 ms | ~11x |
| 300 strokes x 2,500 points = 750k pts (Performance's table) | 458.3 ms | 50.2 ms | ~9x |

`cProfile` on the 2,000x200 scale's `apply_ops` call (5 trials) attributes the remaining ~15-20 ms
almost entirely to disk I/O, not CPU: `posix.replace` ~13 ms/call, `write_text` ~4.6 ms/call,
`_document_json` ~1.8 ms/call (`wire_json()` cache hits for the untouched heavy layer, confirmed by
the same profile showing no time in `Layer.to_wire()`/`json.dumps` for that layer). This matches
Performance's own prior breakdown ("`write_text` + `os.replace` 8 ms" at a similar scale) and is a
pre-existing, bounded-by-file-size cost already present in the old `_persist`, not something this
fix introduces or could remove without changing the atomic-write contract.

Full benchmark script, for reproducibility:

```python
"""RC-B14 before/after measurement. Run:
raster-chart-viewer/.venv/bin/python -I bench_rc_b14.py"""
from __future__ import annotations
import json, sys, time
from pathlib import Path

sys.path.insert(0, "<raster-chart-viewer>/src")
from raster_chart_viewer.mission_layers import (
    FIRST_LAYER_ID, Layer, MissionLayerStore, Stroke, _copy_layer,
)

def build_store(tmp_dir, strokes, points_per_stroke):
    store = MissionLayerStore("aaaaaaaaaaaa", tmp_dir / "mission-layers-aaaaaaaaaaaa.json")
    layer = Layer(id=FIRST_LAYER_ID, name="Layer 1")
    pts = [(float(i), float(i) * 0.5) for i in range(points_per_stroke)]
    for i in range(strokes):
        layer.strokes.append(Stroke(id=f"S{i}", color="red", points=list(pts)))
    store._layers = [layer]
    store._revision = 1
    store._persist()
    return store

def before_cost(store):
    t0 = time.perf_counter()
    working = [_copy_layer(layer) for layer in store._layers]
    json.dumps({"revision": store._revision, "layers": [l.to_wire() for l in working]})
    return time.perf_counter() - t0

def after_cost(store, trials=15):
    store.apply_ops([{"op": "add_layer", "layerId": "SIDE", "name": "Side"}])
    times = []
    for i in range(trials):
        t0 = time.perf_counter()
        store.apply_ops([{"op": "rename_layer", "layerId": "SIDE", "name": f"Side {i}"}])
        times.append(time.perf_counter() - t0)
    return times

# run_scale(...) builds a store at a given (strokes, points_per_stroke), prints
# before_cost() and the median of after_cost()'s trials, for each of the three
# scales in the table above -- see plans/kneeboard-sync/implementation.md.
```

### Files Changed (RC-B14 fix)

- `raster-chart-viewer/src/raster_chart_viewer/mission_layers.py` — `Layer` gained `_wire_json`
  (cache field) and `wire_json()`; new `_copy_layer_if_targeted` and `_document_json`; `apply_ops`
  copies only named layers; `_persist` and new `snapshot_since_json` use `_document_json`.
- `raster-chart-viewer/src/raster_chart_viewer/server.py` — `_handle_get_mission_layers` calls
  `snapshot_since_json` + new `_respond_json_raw` instead of `snapshot_since` + `_respond_json`.
- `raster-chart-viewer/tests/test_mission_layers.py` — 6 new tests (below).
- `raster-chart-viewer/ROADMAP/RC-B14.md`, `raster-chart-viewer/ROADMAP/raster-chart-viewer-roadmap.md`
  — marked done, fix/measurement summary appended.

### Tests Added (RC-B14 fix)

- `test_document_json_matches_json_dumps` — `_document_json`'s string-join assembly is
  byte-identical to `json.dumps` of the equivalent structure (multi-layer, eraser `widthPx`
  included), the safety property the whole caching scheme depends on.
- `test_persisted_file_bytes_equal_document_json` — the on-disk file's bytes equal both
  `_document_json`'s output and a plain `json.dumps` — file format unchanged.
- `test_snapshot_since_json_matches_document_json_and_snapshot_since` — the new raw-JSON GET path
  carries the same information as the old dict-returning `snapshot_since`, both for a changed
  document and for the unchanged-revision cheap path.
- `test_apply_ops_leaves_unrelated_layer_object_and_cache_untouched` — a batch naming only one
  layer never copies or invalidates a sibling layer's cache (object-identity and cached-string
  identity, not just equal content).
- `test_apply_ops_changed_layer_is_what_get_and_disk_return_unrelated_unchanged` — a changed
  layer's new content is what both the GET snapshot and the on-disk file show; the unrelated layer
  in the same document is untouched in both places.
- `test_apply_ops_rejected_batch_changes_nothing_including_cache` — a batch that fails partway
  through leaves `self._layers`'s own live `Layer` object (and its cache) completely untouched,
  including when the first op in the failing batch would have mutated that same layer.

### Checks (RC-B14 fix)

raster-chart-viewer/ (the only subproject touched):
- `ruff format --check`: pass (70 files already formatted)
- `ruff check`: pass (All checks passed!)
- `mypy src` (run from inside the subproject): pass (Success: no issues found in 15 source files)
- `pytest tests -q`: pass (452 passed, 2 skipped — +6 over the prior round's 446, matching the 6
  new tests exactly; all 6 confirmed individually by name in `-v` output)
- `node --test tests/js/*.test.mjs`: pass (356 passed — unchanged, no JS touched by this fix)
