# RC-B14 — `apply_ops` deep-copies the whole mission document on every write, reachable within the document's own stated bounds

- [x] **RC-B14 — `MissionLayerStore.apply_ops` copies every layer's every stroke and every point
  on every single `POST .../ops` call, regardless of which layer or how few points the batch's own
  ops touch. The cost is `O(document size)` per write, not `O(batch size)`, and is measurably
  severe well inside the per-layer bounds the plan itself calls "generous" — not only at an
  adversarial extreme.** #status/done

  **Found during Security deep analysis (Mode 2) of `raster-chart-viewer` RC-5 Stages 1-4,
  2026-12-15** (`plans/kneeboard-sync/security-review.md`, Required Fix). New in this batch:
  `mission_layers.py`'s `apply_ops` is wholly new code (`working = [_copy_layer(layer) for layer in
  self._layers]`, run under the store's lock on every call before any op is applied, so a failed
  batch leaves the live document untouched — the copy exists for that all-or-nothing guarantee,
  but it copies layers the batch never touches).

  **Reproduced directly**, 2026-12-15, against a standalone server instance on a scratch state
  dir (never the live server): filled one layer (`L2`) of one mission document to 2,000 strokes
  of 200 points each (400,000 points total) — **2,000 strokes is exactly this document's own
  declared `MAX_STROKES_PER_LAYER`, but 200 points/stroke is a small fraction of the declared
  `MAX_POINTS_PER_STROKE` (5,000), and 1 of 50 allowed layers (`MAX_LAYERS_PER_MISSION`)**, so the
  document measured here is a modest corner of the space this module's own bounds already permit,
  not an edge case that requires defeating a cap. With the document at that size, a single,
  minimal, entirely unrelated op — renaming a different, empty sibling layer (`L1`) — then cost
  **340-400 ms of server time per call**, measured across 8 consecutive single-op `POST` requests.
  `ThreadingHTTPServer` gives each request its own OS thread, but this is pure-Python CPU-bound
  work (dataclass construction, list comprehension over every point) that holds the GIL for the
  full duration, so it also stalls every other concurrent request on this server, the same
  category `[[RC-B11]]` found worse than an I/O-blocked thread.

  **Why this is worse than a one-off attack cost**: unlike `[[RC-B11]]`'s single costly POST
  (fixed by capping an attacker-grown dimension), this cost repeats on **every** write to a
  mission once its document reaches this size — including the one real user's own next ordinary
  stroke or layer rename, sent from their own device during normal play. A planning session with
  a few thousand freehand strokes (plausible for a real mission-planning sitting, not contrived)
  degrades every subsequent edit for every device polling/editing that mission, not just an
  attacker's own requests. Scaling linearly from the measurement (~0.9 µs/point): one layer at its
  full stated bound (2,000 strokes x 5,000 points = 10,000,000 points) would cost roughly 9 s per
  write; a document using more of its 50-layer allowance scales further still. This is a quadratic
  cost shape over a session's lifetime in the sense this project has already named elsewhere
  (`.claude/agent-memory/security/project_rc4_seam_split_piece_scan_cpu_dos.md`'s "two uncapped
  dimensions multiply" pattern) — here, document size (grown over many past writes) multiplies
  against write frequency (every future write, from any device), not a single request's own input.

  **Risk matrix: probability medium** (reachable by ordinary, well-formed, already-unauthenticated
  write traffic — no malformed input, no cap-pushing needed, well inside the document's own
  declared legal bounds), **impact medium-high** (not merely attacker cost: it degrades the single
  real user's own live drawing experience once a mission's document grows, and at the stated
  per-layer maximum the single-op cost is on the order of several seconds of GIL-held CPU,
  stalling every concurrent request on the server).

  **Recommended fix**: have `apply_ops` copy only the layer(s) a batch's ops actually name (most
  ops touch exactly one `layerId`), reverting just those on failure, rather than deep-copying every
  layer in the document; or track a per-layer, not whole-document, rollback. Either removes the
  `O(document size)` cost per write without changing the batch's own all-or-nothing contract.

  **Fixed 2026-12-15.** `apply_ops` now copies only the layer(s) a batch's own ops name
  (`_copy_layer_if_targeted`, at most once per distinct layer id per batch) instead of every layer
  in the document — Security's own recommended fix. Measuring the copy alone left Performance's own
  dominant cost untouched (`to_wire()`+`json.dumps` over every point, every write and every GET poll
  that sees a change), so each `Layer` now also caches its own `json.dumps(to_wire())`
  (`wire_json()`), invalidated for free the moment a layer is replaced by a fresh copy (never
  carried over from the layer it was copied from); `_document_json` assembles the whole document's
  JSON text by joining each layer's cached text, verified byte-identical to a plain
  `json.dumps` of the same structure (`test_document_json_matches_json_dumps`). `_persist` and the
  new `snapshot_since_json` (what `server.py`'s GET route now sends raw, via a new
  `_respond_json_raw`, skipping a second `json.dumps` pass) both use it, so a write/poll now costs
  O(changed layers) + a cheap string join, not O(document). File format and wire shape are
  unchanged (same test).

  Measured (`raster-chart-viewer/.venv/bin/python -I <bench script>`, scratch state dirs, never the
  live server; "before" is the old cost reconstructed from the still-present, unchanged building
  blocks the old code called over every layer unconditionally — `_copy_layer` + `to_wire()` +
  `json.dumps`; "after" is one real `apply_ops` call naming a different, untouched sibling layer,
  median of 15 trials, same methodology as this entry's own reproduction):

  | scale | before | after (median) | speedup |
  |---|---|---|---|
  | 2,000 strokes x 200 points (400k pts, this entry's own reproduction scale) | 235.9 ms | 21.3 ms | ~11x |
  | 300 strokes x ~1,267 points (~380k pts, performance review's table) | 222.7 ms | 21.2 ms | ~11x |
  | 300 strokes x 2,500 points (~750k pts, performance review's table) | 458.3 ms | 50.2 ms | ~9x |

  The remaining cost is disk I/O (`write_text` + `os.replace`, confirmed by `cProfile`:
  `_document_json` itself is 1-2 ms at these scales, `os.replace` ~10-13 ms), not CPU-bound
  serialization — bounded by file size, not by how much of the document changed, and already present
  (unmeasured) in the pre-fix code's own `_persist`. Full measurement script and command in
  `plans/kneeboard-sync/implementation.md`'s "RC-B14 fix" section.
