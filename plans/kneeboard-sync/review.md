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
