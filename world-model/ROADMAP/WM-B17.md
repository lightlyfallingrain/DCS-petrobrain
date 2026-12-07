# WM-B17 — `describe_position`'s road lookup is ~80 % of its cost

- [ ] **WM-B17 — the nearest-road search decodes and walks whole unclipped `.routes` polylines.**
  #status/open · filed 2026-12-08 from WM-M11 Stage 3's benchmark

  Measured on `syria-full.sqlite` (`world-model/research/2026-12-07-wm-m11-stage3-benchmark.md`):
  `describe_position` makes 2 `features_in_bbox(["road"])` calls at ~20 ms each, ~40 ms of ~50 ms
  at the theatre centre. The cost is `json.loads` of large `.routes` polylines (stored unclipped,
  ~5,600 points / ~120 KB `geom_json` each, `build/ingest_roadnet.py:23`) plus
  `distance_point_segment` over every vertex. Body-layer reaches this on its per-poll path via
  `CalloutScheduler.tick`.

  Why it matters to the pilot: it is the bulk of the time Petrovich spends answering "where am I
  relative to the roads/towns" each poll. At ~1 Hz polling it is not yet a felt problem, so this is
  backlog, not a milestone.

  Directions, unweighed: clip or segment road polylines at build time (also helps the junction build
  cost WM-M11's rejected Stage 4 measured); cache decoded road geometry per connection; a per-segment
  R*Tree. Measure first: the October 101× estimate for WM-M11 item 2 went stale because the data
  grew under it.
