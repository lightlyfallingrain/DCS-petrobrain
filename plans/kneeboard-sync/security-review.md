## Security Deep Analysis: kneeboard-sync (RC-5, Stages 1-4)

DCS World video game add-on (Mi-24P), single-player, LAN-only; nothing here touches real hardware.

**Batch:** RC-5 Stages 1-4 of `plans/kneeboard-sync/plan.md` (`raster-chart-viewer/` only), commit
range `a03e57a2f53734007f81b82d3a1eadb0216d000c..6f84ba3deceb4f215fc47b2e94c506a9e9204b8f`. Stage 5
(mission-interpreter) is not built and is out of scope. Reviewer's approval
(`plans/kneeboard-sync/review.md`) covers three rounds on this same diff range, ending APPROVED;
this pass is independent code-level security analysis, not a re-check of Reviewer's own findings
(all already closed — ordering race, fetch timeout, test coverage).

### Dependency Status

No dependency change. `git diff` on the batch's range touches no manifest/lock file in
`raster-chart-viewer/`.

### What was checked

- Both new routes (`POST /api/v1/missions/<key>/ops`, `GET /api/v1/missions/<key>/layers`) and the
  re-keyed sheets routes (`GET/POST /api/v1/missions/<key>/sheets`) — key validation
  (`is_valid_mission_key`, 12-lowercase-hex) before any filesystem path, confirmed on every route
  that turns a key into a path (`server.py`'s `_handle_get_mission_layers`,
  `_handle_post_mission_ops`, `_handle_list_sheets`, `_handle_create_sheet`), matching the
  established sibling-route convention (`.claude/agent-memory/reviewer/
  feedback_new_route_must_match_sibling_routes_terrain_tier_validation.md`).
- Body/op/item/point bounds in `mission_layers.py` (`MAX_OPS_PER_BATCH` 200,
  `MAX_LAYERS_PER_MISSION` 50, `MAX_STROKES_PER_LAYER` 2000, `MAX_POINTS_PER_STROKE` 5000,
  `OPS_BODY_MAX_BYTES` 512 KiB, `STROKE_WIDTH_PX_MAX`, `LAYER_NAME_MAX`) — all enforced, each with
  a clean `422`/`400`, confirmed by reading every `_apply_*` handler.
  `NaN`/`Infinity`/`-Infinity` rejected at the JSON-parse boundary (`_reject_json_constants`,
  shared with every other route) and again inside `mission_layers.py`'s own
  `_is_finite_number`/`_finite_point`/`_finite_float` for every numeric field an op carries
  (points, `toIndex`, `widthPx`) — no new instance of this project's recurring
  unguarded-non-finite-float category.
- Atomic writes confirmed (`MissionLayerStore._persist`: tmp file + `os.replace`, same pattern as
  `sheets.py`/`calibration.py`). A failed `apply_ops` batch persists nothing and never registers a
  candidate store in the server's dict (confirmed in `_handle_post_mission_ops` and
  `MissionLayerStore.apply_ops`): a losing/malformed request leaves no trace, in memory or on disk.
- JSON body depth/size: the new `/ops` route goes through the same shared `_read_json_body` every
  other JSON route in this subproject uses, so it inherits — not newly introduces —
  `[[RC-B8]]` (`RecursionError` on deeply nested JSON not caught) and `[[RC-B9]]` (no socket read
  timeout); both already filed, non-blocking, not re-filed here.
- CPU cost per request: every individual `_apply_*` op handler is bounded by the small per-mission
  caps above (layer/stroke lookups are `O(layers)` ≤ 50 or `O(strokes)` ≤ 2000, never
  attacker-growable past those caps) — no RC-B11-shaped per-op quadratic blowup. The real finding
  is at the batch level, not the op level: see **Required Fix 1 / `[[RC-B14]]`** below.
- Disk growth from many mission keys: **no cap on the number of distinct mission keys** a running
  process will create a store/file for — see **`[[RC-B13]]`** below.
- Client side (`drawing.js`, `index.html`, `hq-sheets.js`): every `innerHTML` assignment in the
  touched files is a clear-to-empty-string (`toolbarContainer.innerHTML = ""`,
  `penContainer.innerHTML = ""`, line 2542/2547) — grepped the whole diff, none carries a value.
  `parseStore`/`parseStrokeList` (the `localStorage` parse path, now also the path a server
  snapshot's layer list is defensively re-validated through via `applyMissionSnapshot`) build fresh
  objects field-by-field with `isFinitePoint`/`isAllowedColor`/`isSaneEraserWidth` checks at every
  creation path, matching the established checklist
  (`.claude/agent-memory/security/reference_client_side_canvas_storage_review_checklist.md`); no
  spread/`Object.assign` merge of a freshly-parsed object anywhere in the new mission-sync code.
  `?mission=` is validated client-side against the same 12-lowercase-hex pattern as the server
  before it is used to build any fetch URL (`index.html`'s `MISSION_KEY_RE`), and a malformed value
  falls back to standalone mode with only a `console.warn` (U2, confirmed).
  `fetchWithTimeout`/`makeSequentialQueue` (Reviewer's own three rounds already covered these in
  full) introduce no new injection or storage surface — both operate purely on already-validated
  op objects and URLs built from the validated key.
- No secrets/credentials introduced; no new LLM-reachable text (this subproject has no LLM
  component).

### Code Findings

| File:Line | Pattern | Assessment | Action Required |
|---|---|---|---|
| `mission_layers.py` `MissionLayerStore.apply_ops` (`working = [_copy_layer(layer) for layer in self._layers]`) | Whole-document deep copy on every write, `O(document size)` not `O(batch size)` | Measured live: 400,000 points in one layer (a modest fraction of the document's own stated bounds, not an adversarial extreme) makes one unrelated single-op write cost 340-400 ms of GIL-held CPU; scales to multiple seconds at the stated per-layer maximum. Degrades every future write to that mission, including the real user's own next stroke, not just an attacker's requests. New code this batch. Filed `[[RC-B14]]`. | **Required Fix** — see below |
| `mission_layers.py`/`sheets.py`: `mission_layer_stores`/`sheet_stores` dict keyed by mission short key, no cap on distinct keys | Unbounded disk files and in-memory stores, one per distinct valid key that completes a successful write | Measured live: 3,000 distinct keys via ordinary, valid requests created 3,000 files in ~3 s from one unparallelized client; every future server restart re-loads all of them (`_build_mission_layer_stores`/`_build_sheet_stores`), a cost that only grows. `sheets.py`'s exposure to this is new this batch (re-keyed from terrain, a bounded set, to mission key, an open one). Filed `[[RC-B13]]`. | Backlog (not a blocker) — risk matrix below |
| `server.py`'s `_read_json_body`, reused by the new `/ops` route | `RecursionError` on deeply nested JSON not caught; no socket read timeout | Pre-existing (`[[RC-B8]]`, `[[RC-B9]]`), inherited rather than introduced by this batch's new route. Not re-filed. | None (already tracked, non-blocking) |
| `mission_layers.py`/`server.py`: key validation, bounds, atomicity, NaN/Infinity rejection | Checked against every sibling-route convention | Confirmed correct and complete | None |
| `drawing.js`/`index.html`/`hq-sheets.js`: `innerHTML`, `localStorage`/server-snapshot parsing, `?mission=` validation | Checked against this project's established client-storage checklist | Confirmed clean | None |

### Verdict

NEEDS FIXES

### Required Fixes

1. **`mission_layers.py`'s `apply_ops` must stop paying `O(document size)` on every write.**
   (`[[RC-B14]]`, full measurement and reasoning in that entry.) Recommended: copy only the
   layer(s) the batch's ops actually name (almost every op names exactly one `layerId`) and roll
   back only those on a failed batch, rather than deep-copying every layer in the mission's
   document regardless of which one is touched. This keeps the existing all-or-nothing batch
   contract (Reviewer's own round-1 approval of that contract is unaffected) while removing the
   cost that compounds against every future write once a mission's document grows — reachable
   using nothing more than ordinary drawing within this feature's own stated per-layer bounds, not
   an adversarial input. Per `AGENTS.md`'s "A change request from Security or Performance Reviewer
   re-enters the loop": this is implementation work — Implementer → Reviewer (review of the fix) →
   Security (confirm) → DoD, not something to wave through or patch inline here.

### Low-risk finding, presented for a decision (not blocking)

**Finding:** No cap on the number of distinct mission keys `mission_layer_stores`/`sheet_stores`
will create a store (and persistent on-disk file) for — any LAN peer that completes ordinary,
well-formed write requests against enough distinct 12-hex keys can grow disk usage and every future
server-restart reload time without bound. Filed as `[[RC-B13]]`.
**Location:** `raster-chart-viewer/src/raster_chart_viewer/mission_layers.py` (`_handle_post_mission_ops`'s lazy-registration path), `sheets.py`'s equivalently re-keyed `_handle_create_sheet`.
**Probability:** medium — trivially triggered with ordinary, already-unauthenticated write calls; no exploit payload or malformed input needed; matches this project's own "infected machine on the LAN" threat-model case exactly.
**Impact:** low-medium — disk growth and ever-increasing startup-reload cost over sustained repeated requests; no crash demonstrated at the scale measured (3,000 keys), no data exposure or corruption of any existing mission's own data, and the resource consumed is persistent across restarts (unlike `[[RC-B9]]`'s per-connection thread, which is released when the connection ends).
**Recommended action:** cap the number of distinct mission-key stores a running process will create (a generous, unmeasured first cut, matching this module's own existing bounds philosophy), refusing a new key past the cap with a clear error; and/or a periodic/startup sweep of on-disk files for a key untouched in a long time. Cheap, no design change.

Options:
  (A) Ignore — document acceptance of this risk
  (B) Add to todo.md — fix in a future session (already filed as `[[RC-B13]]`, which serves this purpose)
  (C) Fix now — address it in this same round, alongside Required Fix 1
  (D) Stop — do not proceed until this is resolved

Recommendation: (B) — `[[RC-B13]]` is filed and sufficient; this matches this project's own
precedent for `[[RC-B8]]`/`[[RC-B9]]` (bounded, non-crashing resource exhaustion on a single-user
LAN tool, cheap to fix later, not worth blocking a merge over).

### Passed to Reviewer

None — nothing found in this pass falls on the player-experience/correctness side of the line;
everything above is a computer/network-security finding (resource exhaustion at a LAN-facing
boundary), squarely this role's own scope.

---

**Backlog items filed this pass:** `[[RC-B13]]` (low-medium risk, not a blocker — option (B) above),
`[[RC-B14]]` (Required Fix, blocks this batch's DoD until addressed). Both have full write-ups,
measurements and recommended fixes at `raster-chart-viewer/ROADMAP/RC-B13.md` and
`raster-chart-viewer/ROADMAP/RC-B14.md`, and are indexed in
`raster-chart-viewer/ROADMAP/raster-chart-viewer-roadmap.md`.

---

## Confirmation (RC-B14)

Re-run against the fix, `review/rc5-b14-sec` at `103a10558e66f994f9998e1bfb6a5a7d5eb25bdc`
(`git diff 1b8e8ff79aa1c0ab1b345baaf6f1ca55e816465e..103a10558e66f994f9998e1bfb6a5a7d5eb25bdc` —
`mission_layers.py`/`server.py` + tests + `RC-B14.md`/roadmap index/`implementation.md`; no manifest
or lock-file change).

**Independent re-repro, own scratch script, own scratch state dirs (never the live server, never
reusing the Implementer's own benchmark code), same methodology as the original finding** — one
layer filled to 1,900-2,000 strokes x 200 points (~380k points, the same corner of the document's
own declared bounds the original finding used: 1 of 50 layers, well under `MAX_POINTS_PER_STROKE`),
then timing a single, minimal, **unrelated** op (renaming a different, empty sibling layer):

| scale | OLD (reconstructed `_copy_layer`+`to_wire`+`json.dumps` path, same machine) | NEW (fixed `apply_ops`, same machine, same document) | speedup |
|---|---|---|---|
| 1,900 strokes x 200 pts (~380k pts) | median 243.9 ms (8 trials: 211.6-274.4 ms) | median 10.1 ms (8 trials: 8.7-17.2 ms) | ~24x |
| 300 strokes x 2,500 pts (~750k pts) | median 462.0 ms (8 trials: 415.7-479.7 ms) | median 32.4 ms (8 trials: 21.7-83.1 ms) | ~14x |

Both the absolute "OLD" numbers (211-480 ms) and the improvement direction match the Implementer's
own cross-machine table in `raster-chart-viewer/ROADMAP/RC-B14.md` (235.9/458.3 ms before,
~9-11x), confirming the original finding and the fix on an independently-built document and an
independently-reconstructed "before" path, not by re-reading the Implementer's numbers. **Per-write
cost no longer scales with document size** — it is now in the same low-millisecond range regardless
of how large the untouched sibling layer is, consistent with the new O(batch's own layers) +
cheap-string-join + disk-I/O cost shape `RC-B14.md` describes.

**Checked that the fix opens nothing new** (the three things this task flagged to look for,
plus what copy-on-write and a manual string-join assembly generally risk getting wrong):

- **A crafted op defeating copy-on-write** — tried a batch that first mutates the big layer
  (`add_stroke`) then fails on a second, unrelated op (`rename_layer` on a nonexistent layer id).
  The live `self._layers`' `Layer` object for the big layer, and its `.strokes` list object, are
  byte-for-byte the same object after the failed batch as before it (`is` identity, not just equal
  content) — the copy-on-write mutation happened only in the discarded `working` list, exactly the
  all-or-nothing guarantee `_copy_layer`'s own deep copy used to provide at whole-document cost.
  Also confirmed a 20-op batch that repeatedly names the *same* layer id calls `_copy_layer` exactly
  once (counted directly), not once per op — `copied_ids` does its job, so there is no way to force
  `O(batch length)` copies of one layer by repeating its id.
- **Unbounded cache memory** — after a warm-up, took a `tracemalloc` snapshot, ran 50 further
  single-op writes to the same large layer (rename-only, so stroke/point count does not grow), GC'd,
  and snapshotted again. Steady-state growth was a few hundred bytes of `pathlib`/`tracemalloc`
  bookkeeping, nothing attributable to `wire_json()` or `_copy_layer` — each write's superseded
  `Layer` object and its cached string are reclaimed once `self._layers` no longer references them;
  nothing keeps history, an undo log, or multiple cached generations alive. The cache's own memory
  footprint is bounded by the same per-layer caps (`MAX_STROKES_PER_LAYER`/`MAX_POINTS_PER_STROKE`)
  this module already enforces, not a new unbounded dimension.
- **The new raw-JSON response path (`_respond_json_raw`, `snapshot_since_json`)** — identical
  headers/status/content-type/`Content-Length` framing to the existing `_respond_json`, differing
  only in skipping a redundant `json.dumps` call; `Content-Length` is computed from the actual
  encoded payload, so no desync between the declared and sent length. `_document_json`'s manual
  `f'{{"revision": {revision}, "layers": [{layers_json}]}}'` string-join is exercised by
  `test_document_json_matches_json_dumps` and `test_persisted_file_bytes_equal_document_json`
  (byte-identical to plain `json.dumps` of the same structure) — each joined fragment is itself a
  complete, independently-`json.dumps`-escaped object, so the join cannot produce malformed or
  injected JSON regardless of what a layer's name/stroke data contains (already-validated by
  `_apply_*`'s own bounds/finite-number checks, unchanged by this fix).
- Every op kind in `_OP_HANDLERS` (`add_layer`, `delete_layer`, `rename_layer`, `move_layer`,
  `set_layer_visible`, `add_stroke`, `delete_stroke`) carries a `layerId`, so
  `_copy_layer_if_targeted` sees and can copy-on-write every mutating op; the three
  list-repositioning handlers (`move_layer`/`delete_layer`/`add_layer`) are copied too even though
  they only reposition `working` rather than mutating a `Layer`'s own fields — harmless (per that
  function's own docstring), not a gap.
- `ruff check`/`ruff format --check` clean on both touched files; `mypy src` (run from inside
  `raster-chart-viewer/`, per this project's own CWD-only mypy discovery rule) reports no issues;
  full `pytest` run (452 passed, 2 skipped, including the eight new RC-B14 tests in
  `test_mission_layers.py` covering byte-identity, object/cache identity across untouched layers,
  and the rejected-batch-changes-nothing-including-cache case) — no regressions.

### Verdict (RC-B14)

**CONFIRMED FIXED.** `apply_ops` no longer pays `O(document size)` per write; measured cost is now
`O(batch's own touched layers)` plus a cheap string join and disk I/O, independently reproduced at
~14-24x speedup on the same scale that originally showed 340-400 ms (and, at the stated per-layer
maximum, multi-second) per unrelated single-op write. No new vulnerability found in the copy-on-write
mechanism, the per-layer cache, or the new raw-JSON response path. `[[RC-B13]]` (unbounded distinct
mission-key stores) is unaffected by this fix and correctly stays backlog, not re-opened here.
