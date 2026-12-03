# WM-B3 — Measured data-quality figures need to reach their consumers — CLOSED

- [x] **WM-B3 — Measured data-quality figures need to reach their consumers, not just a research
  note.** #status/done Raised 2026-09-29, from `fix/los-elevation-tolerance`: WM-M7's SRTM-vs-DCS accuracy figure
  (mean −7.19 m, stddev 11.52 m) sat correctly recorded in `world-model/ROADMAP.md`'s WM-M7 entry for
  three weeks while `query.line_of_sight.line_of_sight_clear` consumed the elevation grid as if
  exact, causing a real missed-detection defect. The measurement wasn't wrong and the consumer
  code wasn't wrong in isolation — the gap was that nothing connected the two. No fix scoped yet;
  worth asking, next time a grid/store gains a measured error figure, whether every consumer that
  treats that data as exact has been checked against it, rather than trusting a docstring or
  roadmap entry to be read at the right moment.

## Cleanup 2026-12-03

**Closed, not needed.** User, 2026-12-03: *"close WM-B3, reject WM-M11 Stage 2. We use DCS for exact terrain height (and other exact terrain data), world model for terrain understanding in more broad sense."* No in-flight code in body-layer reads the elevation grid any more (line of sight and terrain-ahead come from DCS), so the error figure has no consumer to reach. `[[WM-M11]]` Stage 2, its mechanism, is rejected with it.
