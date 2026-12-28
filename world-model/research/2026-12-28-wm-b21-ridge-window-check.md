# Ridges and valleys from a gathered window: how much margin?

<!-- doc-provenance:start -->
**Evidence for:** [[WM-B21]]
<!-- doc-provenance:end -->

2026-12-28. Offline check (stage P0 of `plans/wm-b21/plan.md`) for Petrobrain, a single-player DCS
World video game add-on; nothing here controls real hardware.

Question: if world-model classifies ridges/valleys per depth-2 snail cell (11.1 km) from heights
gathered in flight, how wide a margin of gathered heights does the cell need to match the whole-tile
output?

Method: `world-model/tools/measure_wm_b21_window_edges.py`, the existing per-tile pipeline steps on one
aligned 90 m lattice. 10 random centres over 24 SRTM tiles (N36–N39, E36–E41), seed 0. Reference: the
same cell with a 15 km margin. Heights are SRTM, not DCS; the edge effect belongs to the classifier.

## Results

| Margin | Classes equal | Within 0.5 km of edge | Skeleton equal | Lines, cell-only trace (recall / precision) | Lines, wide trace | Points at 100 m | Gather at 215 points/s |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 0 | 95.4 % | 80.0 % | 98.4 % | 0.85 / 0.90 | same | 12,346 | 1.0 min |
| 0.9 km | 99.7 % | 98.5 % | 99.9 % | 0.88 / 0.93 | same | 16,670 | 1.3 min |
| 1.35 km | 100 % | 100 % | 99.99 % | 0.89 / 0.93 | same | 19,075 | 1.5 min |
| 1.8 km | 100 % | 100 % | 100 % | 0.89 / 0.93 | 0.92 / 0.93 | 21,642 | 1.7 min |
| 3.6 km | 100 % | 100 % | 100 % | 0.88 / 0.93 | 0.92 / 0.93 | 33,530 | 2.6 min |

Line recall/precision: share of line cells within one cell of the other run's lines. Compute: under
0.1 s per window. Changing only the reference's tracing extent (2–13 km) leaves its lines identical
(recall and precision 1.000).

## Findings

- **Classes and skeleton are exact from 1.8 km of margin**, matching the documented 20-cell margin.
  A cell is ready about 1.7 min after gathering starts, at one 215-point call per second.
- **Lines are not.** About 8 % of line cells still differ at 3.6 km. Tracing and the per-line relief
  (50 m) and length filters judge a whole line; a line cut at the window edge measures less relief and
  is dropped or split differently.
- So the design stores per-cell classes or skeleton (exact once the margin is covered) and traces lines
  over the whole covered area, re-tracing as coverage grows. Lines that reach the frontier of the
  covered area are provisional.

## Not checked

- DCS heights instead of SRTM (mean −7.19 m, σ 11.52 m apart, [[WM-M7]]): changes where lines are,
  not the margin needed.
- A 100 m gathering lattice: the classifier works in cells, so its reach becomes 1.5 km and the margin 2 km.
