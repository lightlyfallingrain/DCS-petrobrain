### Performance Review

Video game add-on context: this is a browser-based kneeboard/chart-planning tool for the Mi-24P
DCS add-on (Petrobrain), single-player, LAN-only; nothing here touches real hardware.

Batch: RC-5 Stages 1-4 (`raster-chart-viewer` only; mission-interpreter's Stage 5 and the manual
Stage 6 acceptance are out of this batch) · `a03e57a2f53734007f81b82d3a1eadb0216d000c..6f84ba3deceb4f215fc47b2e94c506a9e9204b8f`

No hard real-time budget applies here (that starts once Petrobrain Runtime work begins, root
`CLAUDE.md`); this is an offline-ish planning/kneeboard web service. The realistic load assessed,
per dispatch: one user, two devices (desktop + tablet in flight) polling `GET .../layers?since=`
every 1.5 s, a planning session of hundreds of strokes with up to thousands of points each.

### Method

Measured directly against the actual `MissionLayerStore` code (not estimated), via scripts run in
`raster-chart-viewer/.venv`, building synthetic documents at several realistic scales and timing
`apply_ops` (one more `add_stroke` on an already-large document), `snapshot_since` (both the
unchanged and the full-document-resend path), and the component costs inside `apply_ops`
(`_copy_layer`, `to_wire()`, `json.dumps`, disk write). No DCS files or chart imagery were
involved; all data synthetic.

### Findings

#### No-change poll: negligible, as designed

- **Location:** `MissionLayerStore.snapshot_since` / `_handle_get_mission_layers` (server);
  `decideMissionSnapshotAction` → `"revisionOnly"` (client).
- **Measured:** 1000 trials, `since == current revision`: avg **0.0005 ms**, response body **17
  bytes**. Client side, an unchanged poll never calls `applyMissionSnapshot` or `redraw()` — only
  `state.missionRevision` is touched (no-op in practice; `decideMissionSnapshotAction` returns
  `"revisionOnly"` without re-rendering).
- **Risk:** none at any realistic scale — the comparison is `int == int`, independent of document
  size by construction.
- **Action:** none needed.

#### Full-document resend/rewrite cost scales with total document size, not with what changed

- **Location:** `MissionLayerStore.apply_ops` (every `POST .../ops`) and `snapshot_since` when the
  revision differs (every poll that sees a change) — `mission_layers.py`.
- **Measured** (synthetic documents, single layer, realistic point density):

  | document size | file size | one more `add_stroke` (`apply_ops`) | full-doc poll response |
  |---|---|---|---|
  | 50 strokes / 10k points | 191 KiB | 8.5 ms | — |
  | 150 strokes / 45k points (≈ RC-B4's own stress case) | 857 KiB | 35 ms | — |
  | 300 strokes / 150k points | 2.8 MiB | 115 ms | — |
  | 300 strokes / ~380k points | 7.2 MiB | ~340 ms (avg of 20 trials) | 151 ms serialize, 7.4 MiB payload, 159 ms `json.loads` client-side proxy |
  | 300 strokes / ~750k points (upper end of "thousands of points each") | 14.2 MiB | 708 ms | — |

  Breakdown of one `apply_ops` call at the ~380k-point scale: `_copy_layer` (the batch's
  try-then-commit deep copy) **2.8 ms** — cheap, Python's list copy is near-memcpy; `to_wire()`
  (rebuild every stroke's point list for JSON) **154 ms**; `json.dumps` **216 ms**; `write_text` +
  `os.replace` **8 ms**. The two serialization steps dominate, not the copy and not the disk I/O.

- **Why this is real, not hypothetical:** the task's own stated realistic load ("hundreds of
  strokes with up to thousands of points each") lands squarely in the 300-strokes-at-500-to-2500-
  points-per-stroke range measured above — not a stress-test extreme. A single continuous
  freehand pen stroke genuinely produces hundreds to a few thousand points (one per
  `pointermove`), and a planning session accumulates many of them. The current bounds
  (`MAX_STROKES_PER_LAYER=2000`, `MAX_POINTS_PER_STROKE=5000`, up to 50 layers — the plan's own
  "first cuts, not measured") permit documents an order of magnitude larger still; they do not
  protect against this cost curve at all, because the jank already appears well under them.
- **Root cause:** every single op — however small — rebuilds and re-serializes the *entire*
  document (`to_wire()` over every layer/stroke/point, then one `json.dumps`), then rewrites the
  *entire* file to disk, under the store's lock. Cost is O(total document size) per request, not
  O(what changed). This pattern is inherited from `sheets.py`'s existing `SheetStore` (same
  "write whole document, atomic replace" discipline, explicitly by design, per the plan's
  Decisions) — but HQ sheets (route lines, circles, text) never reach this payload size in
  practice, while freehand pen strokes with thousands of points routinely do. The pattern is not
  new in this diff; the workload that stresses it is.
- **Compounding effect on the already-flagged RC-B4 redraw cost:** every poll that sees a changed
  revision triggers one `redraw()` client-side (`applyMissionSnapshotNow`), which strokes every
  point of every layer (RC-B4, still open, unfixed here, out of this batch's scope). This was
  previously driven only by pan/zoom animation frames (and `redraw()`'s own per-frame cost is the
  dominant risk there — far more frequent than 1.5 s). The new poll-triggered call adds at most one
  extra `redraw()` per *actual remote change* (not per poll tick), so it does not materially worsen
  RC-B4's own per-frame cost — but during a burst of active drawing on one device, every other
  polling device now gets a full re-parse-and-redraw roughly once per 1.5 s poll tick for as long as
  the burst lasts, which is a real, new frequency of full redraws that RC-B4's review did not
  anticipate (it only considered pan/zoom).
- **Lock-hold concern** (explicitly asked about in dispatch): `apply_ops` holds the store's lock
  for the full duration of copy + serialize + persist (the ~340 ms / ~708 ms figures above are all
  *inside* the lock). Because `ThreadingHTTPServer` gives each request its own thread, this only
  blocks *other requests to the same mission* (a concurrent poll from the second device, or this
  device's own next queued op via `makeSequentialQueue`) for that duration — not the whole server,
  and not other missions. At realistic scale (a few hundred ms, once per completed stroke) this is
  a real but bounded degradation of poll latency for the other device, not a correctness or safety
  issue, and not something the pilot would notice mid-flight unless actively drawing at the same
  moment the 14 MiB-scale document is reached.
- **Action: MONITOR**, same posture this project already gave the sibling risk (RC-B4,
  "estimated... APPROVED — MONITOR... fix whenever `drawing.js`/this module is next touched").
  This one is now *measured*, not estimated, and credibly reachable at the stated realistic load —
  worth a roadmap entry (mirroring RC-B4's shape) rather than a required fix in this batch, because:
  degradation is gradual within a session (negligible under ~150 strokes/45k points, the common
  case), nothing breaks (ops still succeed, just slower), and the fix that actually reduces total
  cost (cache each layer's own serialized wire representation and rebuild only the touched layer
  instead of the whole document, so `to_wire()`/`json.dumps` scale with what changed rather than
  with total document size) is a real change to this module's internals worth doing deliberately,
  not as a drive-by.
- **Mitigation, if/when picked up** (cheap, local, no wire-format or file-format change — would not
  need Architect escalation):
  1. Cache each `Layer`'s own serialized wire dict (or string), invalidate only the layer an op
     actually touches; `to_wire()`/`persist()` then cost O(changed layer) + O(cheap list of the
     unchanged layers' cached reps), not O(total document).
  2. Separately and independently: take the lock only long enough to mutate `self._layers` and
     copy out `(revision, layers)` for persistence; do the serialize + disk write *outside* the
     lock using that copy. This does not reduce the *acting* device's own op latency (the response
     still waits on persistence), but it stops that latency from blocking the *other* device's
     concurrent poll on the same mission — a smaller, independent, cheap change from (1).

#### Startup restart-scan cost (one-time, not hot path)

- **Location:** `_build_mission_layer_stores` (`server.py`) — reloads every persisted mission's
  full layers document at server start, same shape `_build_sheet_stores` already does for sheets.
- **Risk:** proportional to the number of missions ever flown times each one's document size
  (`MissionLayerStore.__init__` → `_load()` → full `json.loads`). For a single hobbyist's history
  this is a handful of files at most; even at the 14 MiB scale measured above, a `json.loads` of
  that size is sub-second. One-time, at process start, never on a request path.
- **Action:** none needed now; not a credible risk at this project's realistic scale (`MONITOR`
  only in the sense that it would want revisiting if this server were ever expected to carry
  history across many missions indefinitely, which it is not here).

#### Redundant-query check: poll rate itself is not a concern

- Two devices × one poll every 1.5 s for layers, plus one for HQ sheets (gated to mission mode,
  `hq-sheets.js`'s re-pointed poll) ≈ under 100 requests/minute combined against a single-user LAN
  `ThreadingHTTPServer`. Negligible regardless of document size; the cost that matters is *per-
  request* work when a change is seen (covered above), not request frequency.
- **Action:** none needed.

#### Everything else in scope: no credible risk found

- `_apply_one_op`/the individual op handlers (`_apply_add_layer`, `_apply_add_stroke`, etc.) are
  O(layers) or O(strokes-in-one-layer) — small, bounded by the existing caps, and not the dominant
  cost (confirmed by the breakdown above: `_copy_layer` itself, which touches every stroke, is only
  ~3 ms at the scale where `to_wire`/`json.dumps` already cost hundreds of ms).
  server-side early (`_read_json_body(OPS_BODY_MAX_BYTES)`, 512 KiB) before any JSON parse —
  correctly sized against one stroke's worth of points (a 5000-point stroke serializes to well
  under 512 KiB), so this does not itself allow an outsized single request through.
- `hq-sheets.js`'s re-pointing from per-terrain to per-mission polling (Stage 4) is a routing
  change only; HQ-sheet payloads (route lines, circles, text) stay small and were not part of
  this review's measured concern.
- `sendMissionOps`'s sequential queue (`makeSequentialQueue`) plus `fetchWithTimeout`
  (review-round fixes, already in place) bound how long a stuck request can occupy the client's
  send path (5 s timeout) — no unbounded per-request allocation or hang on the client hot path.

### Verdict

APPROVED — MONITOR

The one real, measured risk (full-document reserialize-and-rewrite cost scaling with total
document size on every `ops` POST, and the matching full-document resend/parse/redraw on every
poll that sees a change) is credible at the realistic load this batch was asked to assess, but
degrades gradually, stays well short of anything broken, and has a known, cheap, non-architectural
mitigation that is better done deliberately than as a drive-by fix in this review. Recommend filing
a roadmap backlog entry mirroring RC-B4's shape ("fix if/when heavy sessions are reported as
sluggish, or whenever `mission_layers.py` is next touched") rather than blocking this batch.
