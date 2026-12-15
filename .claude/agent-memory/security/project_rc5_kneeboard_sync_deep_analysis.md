---
name: project-rc5-kneeboard-sync-deep-analysis
description: raster-chart-viewer RC-5 (kneeboard sync, Stages 1-4) security deep analysis -- apply_ops's O(document-size) full-layer copy per write (RC-B14, Required Fix) and unbounded distinct-mission-key store/file growth (RC-B13, backlog), both new from this batch's mission_layers.py and sheets.py's terrain->mission re-keying
metadata:
  type: project
---

Full writeup: `plans/kneeboard-sync/security-review.md`. Verdict: NEEDS FIXES (one Required Fix).
Reviewer's own three-round review (`plans/kneeboard-sync/review.md`) already closed the
client-side ordering race, the fetch-timeout regression it introduced, and test coverage -- this
pass did not re-check those, it's independent code-level security analysis on the same diff.

**Finding 1, Required Fix, `[[RC-B14]]`**: `MissionLayerStore.apply_ops` deep-copies *every* layer's
*every* stroke/point on *every* write (`working = [_copy_layer(layer) for layer in self._layers]`),
regardless of which layer the batch's ops actually touch -- exists for the all-or-nothing batch
guarantee, but pays `O(document size)` per write instead of `O(batch size)`. Measured live: filling
one layer to 400,000 points (2,000 strokes x 200 pts -- 2,000 strokes IS this module's own stated
`MAX_STROKES_PER_LAYER`, but only 1 of 50 allowed layers and 200 of the 5,000-point-per-stroke cap,
so this is a modest corner of the document's own declared legal space, not an adversarial extreme)
made one unrelated single-op write (renaming a different, empty layer) cost 340-400ms of GIL-held
CPU, measured across 8 consecutive requests. Unlike `[[RC-B11]]` (a single costly request, fixed by
capping an attacker-grown dimension), this cost repeats on *every subsequent write to that mission*
-- including the real user's own next ordinary stroke -- so a realistic multi-thousand-stroke
planning session degrades every future edit from every device, not just an attacker's own requests.
Scales to several seconds per write at the stated per-layer max (2,000 x 5,000 = 10M points).
**Pattern for next time**: when a store's "atomic batch" guarantee is implemented as "copy the
whole mutable state, mutate the copy, swap on success," check whether the copy is scoped to what
the batch actually touches or to the whole document -- the former is `O(batch)`, the latter is
`O(document)` and compounds against every future write once the document grows, which a
"first cuts, generous bounds" comment (this module's own) will not have anticipated since nobody
had real usage data when the bound was chosen.

**Finding 2, backlog, `[[RC-B13]]`**: no cap on the number of *distinct mission keys*
`mission_layer_stores`/`sheet_stores` will create a store (and persistent on-disk file) for. Any
LAN peer completing ordinary, well-formed writes against enough distinct 12-hex keys grows disk
usage and every future server-restart reload time (`_build_mission_layer_stores`/
`_build_sheet_stores` glob-scan and eagerly reconstruct one store per persisted key at every
startup) without bound. Measured: 3,000 distinct keys via one unparallelized client thread, ~3s,
3,000 files; reload of that state took 0.096s (cheap at this scale, but linear and never shrinks).
`sheets.py`'s exposure to this is *new* this batch -- before RC-5, `SheetStore` was keyed by
terrain (a small, server-controlled set); RC-5 Stage 4 re-keyed it to mission short key (an open
space), the same shape `mission_layers.py`'s own new code has from scratch. Filed non-blocking,
same class as `[[RC-B8]]`/`[[RC-B9]]`: bounded, non-crashing, no data exposure, recovery is a
restart plus manual cleanup -- but unlike `RC-B9`'s per-connection thread, the resource consumed
here (disk files) is *persistent* across restarts, not released when the attacker stops.
**Pattern for next time**: whenever a store becomes keyed by an externally-supplied identifier
(a mission key, a session id, anything not drawn from a small server-controlled set), check
whether the number of *distinct* such stores is bounded anywhere -- re-keying an existing,
already-reviewed store from a bounded key (terrain, tier) to an open one is easy to miss as "just
a refactor" since the per-store bounds/validation logic is literally unchanged.

**Confirmed clean, worth not re-deriving**: key validation before any filesystem path (every new/
re-keyed route matches the sibling-route convention,
`.claude/agent-memory/reviewer/feedback_new_route_must_match_sibling_routes_terrain_tier_validation.md`);
NaN/Infinity rejection at both the JSON-parse boundary and inside every op validator; atomic writes
(tmp + os.replace); per-op CPU cost bounded by the small per-mission caps (layer/stroke lookups are
O(≤50)/O(≤2000), no RC-B11-shaped per-op quadratic blowup -- the quadratic-style cost found here is
at the batch-vs-document-size level, not the op level); client side (`drawing.js`/`index.html`/
`hq-sheets.js`) holds the established client-storage checklist clean (no innerHTML with a value, no
spread/merge of parsed JSON, `?mission=` validated client-side with the same pattern as the
server before use); the new `/ops` route inherits but does not worsen the already-filed
`[[RC-B8]]`/`[[RC-B9]]` (shared `_read_json_body`).

See also [[project_rc4_seam_split_piece_scan_cpu_dos]] (the sibling "two uncapped dimensions
multiply" pattern this generalizes: there it was per-segment lookup x piece count within one
request; here it's document size (grown over many past writes) x write frequency (every future
write) -- the multiplication happens across requests over a session's lifetime, not within one).
