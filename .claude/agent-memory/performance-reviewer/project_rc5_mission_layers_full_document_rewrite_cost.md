---
name: project_rc5_mission_layers_full_document_rewrite_cost
description: raster-chart-viewer's mission_layers.py (RC-5) reserializes and rewrites the ENTIRE chart-layers document to disk on every single ops POST, and resends/reparses the whole thing on every poll that sees a change — cost is O(total document size), not O(what changed); measured, not estimated, credible at the plan's own stated realistic load (hundreds of strokes, thousands of points each). Verdict MONITOR, not NOW.
metadata:
  type: project
---

`mission_layers.py`'s `MissionLayerStore.apply_ops` copies every layer (`_copy_layer`, cheap —
~3 ms even at ~380k points, Python list copy is near-memcpy), applies the one op, then rebuilds
**every** layer's wire representation (`to_wire()`) and `json.dumps`es the **whole** document
before `os.replace`ing it to disk — all under the store's lock, regardless of how small the one op
actually was. `snapshot_since` does the same full-`to_wire()` rebuild whenever the poller's `since`
doesn't match the current revision (an unchanged poll is genuinely cheap: ~0.0005 ms, 17-byte
reply — only the changed path is the risk).

**Measured** (synthetic documents, `.venv/bin/python -I` against the real module, not estimated):

| strokes / points | file size | one more `apply_ops` call |
|---|---|---|
| 50 / 10k | 191 KiB | 8.5 ms |
| 150 / 45k (≈ RC-B4's own stress scale) | 857 KiB | 35 ms |
| 300 / 150k | 2.8 MiB | 115 ms |
| 300 / 380k | 7.2 MiB | ~340 ms |
| 300 / 750k (upper end of "thousands of points each") | 14.2 MiB | 708 ms |

Breakdown at the 380k-point scale: `_copy_layer` 2.8 ms, `to_wire()` 154 ms, `json.dumps` 216 ms,
disk write 8 ms — **the two serialization steps dominate, not the copy and not the I/O.** This
means the obvious-looking mitigation ("avoid the deep copy") would not help; the real fix is
caching each layer's own serialized wire representation and rebuilding only the touched layer.

**Why this matters beyond the number itself**: the "write the whole document atomically on every
mutation" pattern is inherited, by design, from `sheets.py`'s `SheetStore` (same discipline,
explicitly stated in the plan's Decisions) — but HQ sheets (route lines, circles, text) never
reach a payload size where this costs anything. `mission_layers.py` is the first place this
inherited pattern meets a workload (freehand pen strokes, hundreds to thousands of points each)
that actually stresses it. **If this pattern is copied again for a third store, check what data
volume that store will actually hold before assuming the pattern is free — it was free for sheets,
it is not free for freehand strokes.**

**Compounds [[project_rc2_drawing_redraw_cost_shape]] (RC-B4, still open/MONITOR/unfixed) in
frequency, not in per-call cost**: a poll that sees a changed revision now triggers one extra
`redraw()` (`applyMissionSnapshotNow`) — previously `redraw()` only fired on pan/zoom animation
frames. This is at most one extra full redraw per *actual remote change*, not per poll tick, so it
does not worsen RC-B4's own per-frame cost — but during a burst of active drawing on one device,
the *other* polling device now gets a full re-parse-and-redraw roughly once per 1.5 s poll tick for
as long as the burst lasts. RC-B4's own review only ever considered pan/zoom as the trigger; a
multi-device sync poll is a second, independent trigger for the same unfixed cost, worth noting if
RC-B4 is ever picked up — the fix (offscreen-bitmap bake of finished strokes) would also cap this
poll-triggered cost, not just the pan/zoom one.

**Lock-hold**: the ~340/708 ms figures above are all *inside* `MissionLayerStore`'s lock.
`ThreadingHTTPServer` means this only blocks other requests to the *same* mission (a concurrent
poll from the second device, or this device's own next queued op), not the whole server or other
missions — bounded, not catastrophic, at this project's single-user/two-device scale.

**Verdict given: MONITOR, not NOW** — same posture as RC-B4 itself (that finding was "estimated,
not profiled... APPROVED — MONITOR"; this one is now *measured* and credible at the plan's own
stated realistic load, which makes the monitor-vs-now call closer, not automatic). Reasons it
stayed MONITOR rather than a required fix in that review round: negligible under ~150 strokes/45k
points (the common case); degrades gradually within a session, nothing breaks; the real fix
(per-layer wire-representation caching) is a deliberate internals change worth doing on its own,
not as a drive-by correctness-review fix. Recommended a roadmap backlog entry mirroring RC-B4's
shape rather than blocking the batch. Full review: `plans/kneeboard-sync/performance-review.md`.
