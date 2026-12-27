# WM-B17 — `describe_position`'s road lookup is ~58 % of its cost — REJECTED

- [x] **WM-B17 — the nearest-road search decodes and walks whole unclipped `.routes` polylines — REJECTED 2026-12-23 (user), not fixed.**
  #status/done · filed 2026-12-08 from WM-M11 Stage 3's benchmark. User: *"Lag is not meaningful
  enough to warrant fixing it."*

  Re-measured 2026-12-23 on `syria-full.sqlite` (store rebuilt 2026-12-08), theatre centre
  (-38240, 35167), median of 5: `describe_position` 34.6 ms, of which the `nearest_feature(["road"])`
  lookup is 20.1 ms (~58 %). The cost is `json.loads` of large `.routes` polylines (stored unclipped
  by `src/build/ingest_roadnet.py`; 14,833 roads, `geom_json` avg 29 KB, max 849 KB) plus
  `distance_point_segment` over every vertex. Filing-time figures (~40 of ~50 ms) are in
  `world-model/research/2026-12-07-wm-m11-stage3-benchmark.md`. Body-layer reaches this on its per-poll path via
  `CalloutScheduler.tick`.

  Why it matters to the pilot: it is the bulk of the time Petrovich spends answering "where am I
  relative to the roads/towns" each poll. At ~1 Hz polling it is not yet a felt problem, so it was
  backlog, not a milestone.

  Directions, unweighed: clip or segment road polylines at build time (also helps the junction build
  cost WM-M11's rejected Stage 4 measured); cache decoded road geometry per connection; a per-segment
  R*Tree. Measure first: the October 101× estimate for WM-M11 item 2 went stale because the data
  grew under it.
