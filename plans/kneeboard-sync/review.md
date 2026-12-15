# Kneeboard sync — review (RC-5, Stages 1–4)

DCS World video game add-on (Mi-24P), single-player; nothing here touches real hardware.

Scope: `raster-chart-viewer/` only, Stages 1–4 of `plans/kneeboard-sync/plan.md`, diff
`a03e57a2..5810d0c5`. Stage 5 (mission-interpreter) and Stage 6 (manual cross-service acceptance)
are correctly out of this pass — not built, not flagged here as missing.

Checks run and passing on this diff: `ruff format --check` (68 files), `ruff check` (clean),
`mypy src --strict` (15 files, clean, run from inside the subproject), `pytest tests -q` (444
passed, 2 skipped), `node --test tests/js/*.test.mjs` (342 passed). Matches the implementer's own
reported numbers.

### Review Confidence

Full read of `mission_layers.py`, the new/changed routes in `server.py`, the mission-sync additions
in `drawing.js` (ids, `applyOpLocally`, `applyMissionSnapshot`, the poll/pending/deferred-snapshot
machinery), `hq-sheets.js`'s re-gating, `index.html`'s `?mission=` handling, the `sheets.py`
re-keying, `send_test_sheet.py --mission`, and the corresponding test files. Not independently
re-run: the live two-tab/two-device acceptance (Stage 3/6's own manual step — correctly deferred,
not fabricated here).

### Required Fixes

1. **A device's own unsequenced `delete_stroke` + reused-id `add_stroke` can race at the server
   and silently drop the user's own new stroke.** `drawing.js`'s stroke ids are "next unused among
   what currently exists" (`nextStrokeId`, confirmed by the implementer's own
   `.claude/agent-memory/implementer/project_raster_chart_viewer_ids_are_reused_after_delete.md`):
   deleting the *highest*-numbered stroke in a layer and then drawing a new one reuses that exact
   id. Every mutation is its own independent `fetch()` (`sendMissionOps`, called separately at
   lines 2142/2382/2677/2698/2725/2741/2764/2792) — nothing queues or awaits the previous op before
   sending the next, and `server.py`'s handler has no `protocol_version` override, so each request
   is its own connection to a `ThreadingHTTPServer` with no cross-request ordering guarantee.
   Concretely: user undoes a stroke (`delete_stroke "S3"`, in flight) and immediately draws a new
   one that reuses `"S3"` (`add_stroke "S3"`, also in flight). If the server happens to process the
   *add* before the *delete* — plausible, since nothing enforces send order — `_apply_add_stroke`
   rejects it with `422 "stroke id already exists"` (the still-present old `S3`). `sendMissionOps`'s
   `settle()` drops a failed batch from `missionPending` with **no retry and no rollback**
   (comment at line ~1380 explicitly accepts this, reasoning "the next poll's snapshot reconciles
   this device's view either way"). But the next poll's snapshot — once the *delete* lands — shows
   zero strokes, and `applyMissionSnapshotNow`'s replay only has the (already-settled-and-dropped)
   failed add left to replay, i.e. nothing. The user's redraw, already shown on screen
   optimistically, **silently vanishes from their own tab** at the next poll (~1.5 s later), never
   persisted, never retried, with no error shown.
   This is a different, narrower hazard than the one the plan's own "Risks" section accepts
   ("two devices both... minting the same id... at the same moment... the later op simply
   overwrites" — which describes a *different* device, at the *same* moment; this is the *same*
   device, moments apart, via ordinary undo-then-redraw). It needs either (a) a cheap mitigation —
   sequence a device's own `sendMissionOps` calls (a simple promise chain so this device's ops
   always *arrive* in the order they were made, closing the race outright and costing a handful of
   lines), or (b) if the user accepts the residual risk as-is, say so explicitly next to the plan's
   existing risk note (its current wording does not describe this mechanism and should not be read
   as having pre-accepted it). I'd recommend (a): it is cheap, removes a real silent-data-loss path
   for the single-device case (the common one, "sequential use in practice"), and does not need the
   server-minted-id rework the plan already ruled out as overkill.

2. **The two main-loop amendment rules — the headline Stage 3 correctness guarantees — have zero
   automated test coverage.** `onMissionSnapshot`/`applyMissionSnapshotNow`/
   `maybeApplyDeferredMissionSnapshot` (drawing.js ~1420–1462) implement "a poll must not replace
   the live store mid-stroke" and "a poll must not undo this device's own just-sent edit" — exactly
   the two rules the user added on review of this stage. Neither is exported to `core` (unlike
   `applyOpLocally`/`applyMissionSnapshot`, which are and are tested), so `node --test` cannot reach
   them; nothing else in the test suite drives them either (`grep -n "missionPending\|
   missionDeferredSnapshot\|onMissionSnapshot"` over `tests/js/drawing.test.mjs` returns nothing).
   This project already has a named convention for "this controller glue is DOM/fetch-gated and
   untested" (`hq-sheets.test.mjs`'s and `calibration.test.mjs`'s own header comments say so
   explicitly) — but that convention covers *poll cadence*, not *correctness-critical state-machine
   logic that was added specifically because an earlier cut got it wrong*. Per this role's own
   standing finding (`.claude/agent-memory/reviewer/
   feedback_untested_branch_correct_but_uncovered_is_still_a_required_fix.md`): a deliberately
   designed, documented branch of logic with zero coverage is a required fix even when it currently
   behaves correctly by inspection. The deferred-snapshot flag, the pending-array replay, and the
   "never regress past a known revision" guard (`doc.revision < state.missionRevision`) are all pure
   decisions over `(state, doc)` that could be factored out next to `applyOpLocally` and unit tested
   without a DOM or a real fetch — at minimum, extract and test the branch logic of
   `onMissionSnapshot` (mid-stroke defer vs. immediate apply) and the pending-replay order in
   `applyMissionSnapshotNow`.

### Optional Refinements

- `sheets.py`'s `SheetStore.__init__` now takes and stores `key` (`self._key`), but nothing in the
  module reads it back (`grep -n "_key\b" sheets.py` finds only the assignment). Harmless, but if
  it has no planned near-term use, it's dead state; if it's kept for an upcoming log/debug need, a
  one-line comment saying so would save the next reader re-deriving the question.
- The malformed-mission-key → `400` behaviour is tested for the `/layers` and `/ops` routes
  (`test_get_mission_layers_invalid_key_is_400`, `test_mission_ops_invalid_key_is_400`) but not for
  the sheets routes, even though `_handle_list_sheets`/`_handle_create_sheet` both run the same
  `is_valid_mission_key` check (confirmed by reading `server.py`). The behaviour is correct and
  present; only the test parity with its siblings is missing. Low cost to add, low risk if left for
  a later pass given the code path is shared with the already-tested mission-layers routes.
- The plan's own "Risks" wording for client-minted-id collision ("the later op simply overwrites
  the earlier one's content under that id") doesn't match either stroke op's actual behaviour
  (`add_stroke` on a colliding id *rejects* with 422, it doesn't overwrite; only `delete_stroke`
  blindly matches by id with no version check). Worth a one-line correction next to that note so a
  future reader doesn't reason from a description that isn't how the code works — tied to Required
  Fix 1 above, not a separate ask.

### Verified as sound

- **Standalone vs. mission stores never merge; unknown key → one empty layer without persisting.**
  `fresh_layers_document()`/`_handle_get_mission_layers` confirmed: a GET for a key this process
  has never written for returns the fresh document without ever touching `mission_layer_stores` or
  disk; only a *successful* `apply_ops` registers the store (`candidate_only` guard in
  `_handle_post_mission_ops`). `applyMissionSnapshot` keeps HQ-merged layers separate from synced
  ones and never writes standalone `localStorage` content into a mission document or vice versa
  (`state.missionKey` gates `loadStrokes`/`saveStrokes` off entirely in mission mode).
- **Malformed `?mission=` falls back silently to standalone mode** (U2) — `index.html`'s
  `MISSION_KEY` IIFE, `console.warn` only, confirmed.
- **HQ sheets per mission, first-write-wins terrain.** `_handle_create_sheet`'s `candidate_only`
  branch only consults `body["terrain"]` when no store exists yet for that key; a later create for
  the same key keeps the original store/fit regardless of what `terrain` it's given — covered by
  `test_create_sheet_second_create_ignores_a_different_terrain_field`. This is a reasonable reading
  of the plan's "a mission is always exactly one terrain" decision.
- **Server-side bounds and key validation before any filesystem path.** Every route that turns a
  key into a path (`mission-layers-<key>.json`, `hq-sheets-<key>.json`) validates with
  `is_valid_mission_key` (12-lowercase-hex) first, `400` on failure, confirmed in `server.py` for
  every new/changed route. Atomic write (`os.replace` via a `.tmp` sibling) confirmed in both
  `mission_layers.py` and `sheets.py`. Restart reload confirmed by test
  (`test_mission_layers_persist_across_server_restart`,
  `test_persistence_across_server_restart` for the re-keyed sheets, which also exercises
  `_build_sheet_stores`'s terrain-from-disk lookup end to end). NaN/Infinity rejection confirmed at
  the body-parse boundary (`_reject_json_constants` wired into `_read_json_body`, used by both new
  routes) and inside `mission_layers.py`'s own op validators (`_is_finite_number`/`_finite_float`/
  `_finite_point`), with tests (`test_mission_ops_nan_point_is_400`, etc.).
- **Docs current.** `raster-chart-viewer/CLAUDE.md`'s Structure/API sections were updated in the
  same diff for the re-keyed routes, the new module, and all three JS modules' mission-mode
  behaviour; spot-checked against the actual route table in `server.py` and found accurate,
  including the RC-4 → RC-5 `terrains/<terrain>/sheets` → `missions/<key>/sheets` rename being
  called out explicitly rather than silently dropped.
- Scope fit: no module outside the plan's own file list was touched (confirmed against the diff
  stat); mission-interpreter is untouched, matching the dispatch's Stage 5 exclusion.

### Verdict

NEEDS REVISION

Required Fix 1 is a real, user-visible silent-data-loss path reachable in the project's own
licensed usage pattern ("sequential use in practice", one device at a time) — not merely the
two-devices-at-once risk the plan already priced in — and is cheap to close. Required Fix 2 asks
for test coverage of logic that exists specifically because an earlier cut of this same stage was
corrected; shipping it with zero coverage repeats a pattern this project has already paid for once
(`feedback_untested_branch_correct_but_uncovered_is_still_a_required_fix.md`). Everything else
checked — standalone/mission isolation, U2, HQ-sheets re-keying and first-write-wins terrain,
bounds/validation/atomicity/restart/NaN-Infinity, and doc currency — is sound and matches the plan.

---

## Re-review (RC-5 review fixes round), 2026-12-15

Diff: `b47fa9e4..20016af6` (review fixes on top of the round-1 NEEDS REVISION). Inputs:
`plans/kneeboard-sync/implementation.md`'s "Review fixes" section (2026-12-15), this file's own
round-1 findings above, `plans/kneeboard-sync/plan.md`.

Checks re-run directly on `20016af6` (not just taken on the implementer's word): `ruff format
--check` (68 files, pass), `ruff check` (pass), `mypy src` from inside the subproject (pass, 15
files), `pytest tests -q` (446 passed, 2 skipped — matches), `node --test tests/js/*.test.mjs` (352
passed — matches). Also mutation-tested `decideMissionSnapshotAction`'s `defer` branch and
`applyMissionSnapshotAndReplay`'s replay loop directly (not relying on the implementer's own
counterfactual-run report): both mutations turned exactly the expected new tests red and nothing
else; file restored, `git status` clean afterward.

### Required Fix 1 (ordering race) — closed, but the fix itself opens a narrower, new hazard

The FIFO queue (`makeSequentialQueue`) correctly closes the exact race described in round 1: a
device's own `sendMissionOps` batches now wait for each prior response before the next fetch is
even issued, so arrival order at the server matches send order. Confirmed by reading the code and
by the queue's own two unit tests (both verified by mutation above, and independently: a rejecting
task does not stall or skip the next one, matching the dispatch's own question).

**But the dispatch's other question — "can one hung/slow request stall every later edit from that
device indefinitely" — is the real remaining problem, and the fix as shipped does not answer it.**
Before this fix, every `sendMissionOps` call was its own independent, unawaited `fetch()`: a
request that never settles (no response, no error — just hangs) would only ever stall *that one
batch*, since nothing else depended on it. After this fix, every later batch from the same device
is enqueued *behind* the current one and its `fetch()` is never even issued until the current one's
promise settles. Neither side bounds how long that can take:

- Client: `fetch()` has no default timeout, and nothing in `drawing.js` (`grep -n "AbortController\|
  signal:\|timeout" static/*.js` — nothing) sets one. A response that never arrives means the
  enqueued task's promise never settles, full stop.
- Server: `RC-B9` (`raster-chart-viewer/ROADMAP/RC-B9.md`, open) is exactly this failure mode from
  the other end — `RasterChartViewerHandler` sets no socket `timeout`, so an incomplete request
  (the client-side half of "flaky Wi-Fi") leaves the server thread blocked on `rfile.read`
  indefinitely, never sending a response at all.

Put together, the project's own named risk case — a tablet on flaky Wi-Fi, mid-flight — is exactly
the scenario that now stalls **every subsequent edit this device makes**, not just the one in
flight: each new stroke/undo/layer-op after the stuck one is applied optimistically to the local
`state.store` (so the pilot sees it drawn) but is queued behind a `fetch()` that may never resolve,
and is therefore never even sent to the server, with nothing telling the user this has started
happening. This is a regression the fix itself introduces (serialization trades the original race
for an unbounded head-of-line block), it is reachable via the exact flaky-connection scenario this
project's own risk section (`RC-B9`) already names on the server side, and there is no existing
timeout pattern anywhere in this codebase to fall back on (`grep` above, same result for
`hq-sheets.js`/`calibration.js`).

**Required**: give `enqueueMissionOp`'s own fetch a bounded lifetime — an `AbortController` with a
short timeout (a few seconds is ample per RC-B9's own recommended fix for the server side) wrapping
the `fetch()` call inside `sendMissionOps`, so a hung request is treated as a failed one (settles,
warns via the existing `console.warn`, drops from pending) and the queue is never blocked longer
than that bound. This does not reopen the original race (the queue still waits for *a* settlement,
timeout or real response, before the next task starts) and is a small, local addition next to the
code this round already touched.

### Required Fix 2 (test coverage) — closed

`decideMissionSnapshotAction` and `applyMissionSnapshotAndReplay` are correctly extracted as pure,
`core`-exported functions, reachable from `node --test` with no DOM/fetch, mirroring
`applyOpLocally`/`applyMissionSnapshot`'s existing pattern. The five + three new cases cover exactly
the branches round 1 named as uncovered (ignore/revisionOnly/defer/apply; replay order; the
amendment itself — a snapshot that predates this device's pending op must not make it vanish;
empty/absent pending list). Both the `defer` branch and the replay loop were independently
mutation-tested above and caught by exactly the expected new test(s), confirming these are real
assertions, not decorative coverage. `onMissionSnapshot`/`applyMissionSnapshotNow` themselves stay
thin DOM-gated wrappers, consistent with this project's existing "DOM/fetch glue is untested, pure
core is" convention.

### Monotonic-id decision — reasoning holds

Declining server-/client-minted monotonic ids is sound on its own terms. The ordering fix fully
closes the single-device race that motivated the suggestion (same device, undo-then-redraw,
moments apart) without any id scheme change. The residual two-device risk (independent offline
devices minting the same id from the same stale snapshot) is unaffected by a client-side "highest
seen" counter either, since two devices reconnecting from the same stale snapshot would still carry
independently-stale counters — only server-minted ids close that case, and the plan already
considered and rejected that for this iteration. Nothing about the ordering fix changes that
analysis, and the cost argument (new field in both the client's stored-store shape and the server's
on-disk document shape, no migration story for existing data) is accurate on inspection of
`mission_layers.py`'s and `drawing.js`'s own persisted shapes.

### Mid-task accidental revert — verified, nothing lost

Diffed every line added by the original Stage 1–4 work (`a03e57a2..5810d0c5`, `drawing.js` only)
against the final file at `20016af6`: of 449 added lines, exactly 13 are not present verbatim, and
all 13 are lines from the three functions this review-fix round intentionally rewrote
(`sendMissionOps`'s fetch body, `applyMissionSnapshotNow`'s body, `onMissionSnapshot`'s body) —
each superseded by the thin-wrapper/pure-core split this round made, not lost. Every function name
added by the original diff (`nextStrokeId`, `deleteStroke`, `mintStrokeId`, `findLayerById`,
`applyAddLayerOp`, `applyAddStrokeOp`, `applyOpLocally`, `applyMissionSnapshot`) is present exactly
once in the final file. The implementer's own account of a mid-restore accidental `git checkout --
<file>` revert, caught and reapplied, checks out: nothing from the original Stage 1–4 work is
missing in the final diff.

### Optional refinements — all addressed

`_key` dead-state question answered with a one-line comment in both `sheets.py` and
`mission_layers.py` (parity, as the implementer noted `mission_layers.py` had the identical
unexplained pattern). Sheets-route malformed-key test parity added
(`test_list_sheets_invalid_key_is_400`, `test_create_sheet_invalid_key_is_400`) and confirmed by
reading both tests and running them. Plan's "Risks & Unknowns" wording corrected to separate which
op kinds reject vs. silently act on a colliding id, and to disclaim the single-device race (now
closed) from the still-open two-device risk — read against `mission_layers.py`'s `_apply_*`
handlers and found accurate.

### Verdict

CHANGES REQUESTED

Required Fix 2 is closed cleanly, confirmed by mutation. Required Fix 1's actual race is closed,
but the fix as built trades it for a new, reachable hang: the project's own already-filed `RC-B9`
names the exact flaky-connection scenario from the server side, and the client now has no
equivalent bound on the other end, so the one-device case this round's own fix was meant to make
safer (tablet, flaky Wi-Fi, in flight — this project's stated normal use) can now go fully silent
instead of merely racing. This is a small, local addition (a fetch timeout inside
`sendMissionOps`), not a design change, and does not require another full round — recommend
Implementer → this role again on that one change only.

### Review Confidence (re-review)

Full read of the `b47fa9e4..20016af6` diff (all seven changed files) and the three required-fix /
decision / optional-refinement claims in `implementation.md`'s "Review fixes" section. All reported
check numbers independently re-run, not taken on trust. Two mutation tests run directly against the
new pure-core logic. Not independently re-run: the live two-tab/two-device acceptance (unchanged
from round 1 — still Stage 3/6's own manual step).

---

## Re-review 2 (RC-5 timeout fix), 2026-12-15

DCS World video game add-on (Mi-24P), single-player; nothing here touches real hardware.

Diff: `6e2e052d80fd3db06e8efd5dd02dbdce4ebcfd8f..5f2674ec3313ee588f075be553e38f751f05970b`
(`raster-chart-viewer/static/drawing.js`, `raster-chart-viewer/tests/js/drawing.test.mjs`,
`plans/kneeboard-sync/implementation.md`'s "Review fixes" note). Scope: the Re-review round's
single Required Fix 1 (bound `sendMissionOps`'s fetch to a fixed lifetime) only — nothing else in
the diff.

### What was checked

- **The hung request now settles and the queue moves on.** `fetchWithTimeout` races the injected
  `fetchImpl` against a `setTimeout(timeoutMs)`; on timeout it rejects with an `Error`, which flows
  into `sendMissionOps`'s existing `.catch()` (warn-and-drop via `settle(null)`) — the same path a
  real network error already took, so the enqueued task's promise always settles and
  `makeSequentialQueue` starts the next queued task. Confirmed by reading the code and by running
  `fetchWithTimeout inside makeSequentialQueue: a hung request does not block a later queued op`,
  which reproduces exactly the regression named in the prior round (hung `fetch`, second queued op
  must still start and complete) and passes.
- **Timer cleared on success — no leaked timer, no late abort.** Both branches of
  `fetchImpl(url, opts).then(...)` call `clearTimeout(timer)` before resolving/rejecting, so a
  fetch that settles before `timeoutMs` leaves no pending timer and never calls `controller.abort()`.
  Covered by the two fast-settle tests (resolve and reject paths), both passing.
- **A late-arriving settlement after timeout cannot double-settle or fire late.** The `timedOut`
  flag gates the `fetchImpl` callbacks: once the timeout has rejected the outer promise, a
  subsequently-arriving real response or error still clears the timer but is not passed to
  `resolve`/`reject`. (Native `Promise` would itself no-op a second settle attempt, so this is
  belt-and-braces, not load-bearing — noted, not a finding.) No test exercises this exact ordering
  (real response arriving *after* the timeout has already fired), but nothing in the mechanism
  makes it plausible to fail; not required given how small and inspectable the guard is.
- **An aborted request whose op the server actually applied causes no harm on the next poll.**
  `controller.abort()` is best-effort cancellation of the client's own connection; it does not
  retract work the server may have already completed before the abort signal reached it. On
  timeout, `sendMissionOps`'s `.catch()` only calls `settle(null)` — removes the batch from
  `state.missionPending`, does **not** roll back the optimistic apply already made to
  `state.store`. If the server did apply the op, the next poll's snapshot will show the same
  revision/state the client already optimistically holds, so nothing changes visibly. If the
  server did not apply it, the existing (pre-existing, not part of this fix) "next poll reconciles"
  design — already reviewed and approved in round 1 — is what governs, unchanged by this diff. No
  new divergence is introduced by adding the timeout.
- **Nothing else changed.** `git diff --name-only` on the two shas lists exactly the three expected
  files; `git status --porcelain` on the worktree is clean. The only non-test, non-doc code change
  is `fetchWithTimeout`, its export, the `MISSION_OPS_FETCH_TIMEOUT_MS` constant, and
  `sendMissionOps`'s call site plus the comment naming the new third cause of a dropped batch — all
  exactly the shape the dispatch described.

### Checks (re-run directly, not taken on the implementer's word)

- `node --check static/drawing.js`: pass.
- `node --test tests/js/*.test.mjs`: pass — **356 passed**, 0 failed (matches
  `implementation.md`'s reported count; +4 over the prior round's 352, matching the four new
  `fetchWithTimeout` cases).

### Tuning-constant check

`MISSION_OPS_FETCH_TIMEOUT_MS = 5000` is a plain module-level literal, not routed through
`body-layer/src/tuning.py` — correct, since the loader does not exist outside body-layer
(root `CLAUDE.md`, "Behaviour-affecting constants"). Its comment names the source (RC-B9's own
recommended server-side read-timeout figure) and flags that it would want the mechanism if this
subproject grows one, per that rule.

### Minor observation (optional, not a finding)

The `.catch()` handler's `console.warn` text still reads "batch failed to reach the server
(network error)" for a timeout-caused rejection, even though it is no longer only a network error.
Purely diagnostic text with no functional effect — optional to distinguish the two in the log
message, not required.

### Verdict

APPROVED

Required Fix 1 (bound the fetch's lifetime) is closed correctly: the hung-request/head-of-line
regression the prior round identified is demonstrably fixed (test reproduces it), the timer is
cleaned up on every settlement path, a late real response after timeout cannot double-settle, and
the existing "next poll reconciles" design already covers the one new edge case this fix could have
introduced (a server-applied op whose client-side request was aborted). No other file in the diff
changed outside this one fix's scope.

### Review Confidence (re-review 2)

Full read of the complete diff (all three changed files). All reported check numbers
independently re-run (`node --check`, `node --test`), not taken on trust. Not independently
re-run: the live two-tab/two-device and flaky-Wi-Fi acceptance (unchanged from prior rounds —
still a manual step); the late-settle-after-timeout ordering above was reasoned through rather than
reproduced with fake timers, flagged above as not required.

---

## Re-review 3 (RC-B14)

DCS World video game add-on (Mi-24P), single-player; nothing here touches real hardware.

Scope: Security change request RC-B14 (`raster-chart-viewer/ROADMAP/RC-B14.md`) — `apply_ops`'s
whole-document deep copy on every write. Diff `1b8e8ff7..103a1055`:
`raster-chart-viewer/src/raster_chart_viewer/mission_layers.py` (copy-on-write of only the
layer(s) a batch's own ops name, plus a per-layer cached `json.dumps(to_wire())` and a
`_document_json` string-join assembler), `server.py` (GET route sends the pre-serialized JSON text
directly via a new `_respond_json_raw`), `tests/test_mission_layers.py` (6 new tests),
`RC-B14.md` and the roadmap index entry marked fixed, `implementation.md`'s "RC-B14 fix" section.
Inputs read: `raster-chart-viewer/ROADMAP/RC-B14.md`, `plans/kneeboard-sync/security-review.md`,
`plans/kneeboard-sync/performance-review.md`.

### What the fix could break — checked by reading every call site, not the file list

**Every op handler that mutates a `Layer` object's own fields goes through copy-on-write, keyed on
the same `"layerId"` field each handler itself reads first.** Grepped the module for every
in-place mutation of a `Layer`'s fields: exactly four sites —
`_apply_rename_layer`'s `.name =`, `_apply_set_layer_visible`'s `.visible =`,
`_apply_add_stroke`'s `.strokes.append(...)`, `_apply_delete_stroke`'s `.strokes.pop(...)`. Each of
those four functions reads `op.get("layerId")` as its own first step, before anything else — the
exact field `_copy_layer_if_targeted` inspects to decide which layer to copy. There is no op type
in `_OP_HANDLERS` that mutates a layer's fields through any other key (no nested id, no index-only
addressing). `add_layer`, `delete_layer` and `move_layer` only reorder the `working` *list*
(append/pop/insert) — never a `Layer` object's own fields — and `working` is already `list(self._layers)`,
a fresh list object each call, so reordering it never touches `self._layers`'s own list. No missed
mutation path exists.

**Mutation test, not just reading.** Patched `_copy_layer_if_targeted` to a no-op (simulating the
exact defect class this check is for — a handler whose mutation silently bypasses copy-on-write)
and re-ran the suite: 3 of 452 tests failed —
`test_apply_ops_batch_atomic_on_failure`, `test_persistence_across_restart`, and this round's own
`test_apply_ops_changed_layer_is_what_get_and_disk_return_unrelated_unchanged`. The guard is
load-bearing, not a comment; reverted the patch (confirmed `git status --porcelain` clean before
continuing).

**Cache can't be stale after restart.** `MissionLayerStore._load()` builds fresh `Layer` objects
via `_layer_from_disk` for every layer on disk; `_wire_json` is a dataclass field with
`default=None, init=False`, so every freshly constructed `Layer` — on load, on copy, on op-handler
creation (`add_layer`, `delete_layer`'s replacement layer) — starts uncached regardless of path.
No code path constructs a `Layer` with a pre-populated cache.

**Raw-JSON response path (`_respond_json_raw`) matches `_respond_json` exactly**: same
`send_response(status)`, same `Content-Type: application/json`, same `Content-Length` computed
from the actual payload bytes, same body bytes (`test_snapshot_since_json_matches_document_json_and_snapshot_since`
confirms `json.loads(snapshot_since_json(...))  == snapshot_since(...)` for both the
changed-document and unchanged-revision branches). Only difference is skipping a second
`json.dumps` pass — not a wire-shape change.

**HQ-sheet layers unaffected** — `sheets.py`/`hq-sheets.js` are untouched by this diff (not in the
file list), and this module's own docstring already states an HQ-sheet layer never passes through
`apply_ops`.

**Atomicity preserved.** `test_apply_ops_rejected_batch_changes_nothing_including_cache` fails a
batch partway through *after* a mutating op on the same layer already ran in `working`, and
confirms the live `self._layers` object (and its cache) is untouched — the copy-on-write mutation
only ever lands on the discarded `working` list until the whole batch succeeds.

### Checks (re-run directly)

From inside `raster-chart-viewer/`: `.venv/bin/ruff format --check` — 70 files already formatted.
`.venv/bin/ruff check` — all checks passed. `.venv/bin/mypy src` — success, no issues, 15 source
files. `.venv/bin/python -m pytest -q` — **452 passed, 2 skipped** (89s), matching
`implementation.md`'s reported count (+6 over the prior round's 446, matching the six new RC-B14
tests).

### Test coverage

The six new tests cover: byte-identity of the cached-join assembly vs. plain `json.dumps`
(`test_document_json_matches_json_dumps`), the on-disk file's bytes (`test_persisted_file_bytes_equal_document_json`),
`snapshot_since_json` vs. the old dict-returning `snapshot_since` in both branches, object-identity
proof that an untouched layer is the *same* object (not merely equal) across a batch that names a
different layer, the same for a batch where one layer changes and a sibling's on-disk bytes don't,
and atomicity-with-cache on a rejected batch. No dedicated test exercises `rename_layer` or
`set_layer_visible` going through copy-on-write specifically (only `add_stroke` is used as the
mutating example in the object-identity tests) — not required, since the guard it would exercise
is the same single `"layerId"`-keyed lookup already proven load-bearing by the mutation test above,
not per-handler logic. Noted as optional, not a gap.

### Scope

No more and no less than the required fix: the module's own op-handler surface and GET route are
touched, nothing in `sheets.py`, the mission-interpreter side, or the JS client. The roadmap entry
and index line are updated to `#status/done` with the measurement table from
`implementation.md`. `git status --porcelain` on the worktree is clean; nothing left uncommitted.

### Verdict

APPROVED

RC-B14's required fix is closed correctly: the previous whole-document deep copy is replaced by a
copy limited to the layer(s) a batch's own ops name, verified against every op handler's own
mutation site (not just the two the tests exercise), confirmed load-bearing by mutation testing,
and the companion per-layer JSON cache this fix needed to actually remove the dominant cost
(Performance's own finding) is proven byte-identical to plain serialization and correctly
invalidated by construction rather than by an explicit invalidation step.

### Review Confidence (re-review 3)

Full read of both changed source files end to end (not diff-only), plus a targeted check of every
op handler for mutation sites not reachable through the stated checklist concern (layer targeted by
something other than `layerId`) — none found. Verified by mutation (disabling the copy-on-write
guard), not only by reading: 3 failures confirm it is load-bearing. All checks re-run directly from
inside the subproject, not taken from `implementation.md`'s own report. Not independently
re-verified: the measured timing table in `RC-B14.md` (before/after ms, the benchmark script
referenced in `implementation.md`) — plausible given the mechanism (copy + serialize only changed
layers vs. the whole document) and consistent with Performance's prior findings, but the benchmark
script itself was not re-run in this pass.
