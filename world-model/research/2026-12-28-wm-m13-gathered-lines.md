# Ridge/valley lines from gathered heights: judged whole, cut to the cell

<!-- doc-provenance:start -->
**Evidence for:** [[WM-M13]]
<!-- doc-provenance:end -->

2026-12-28. Offline check for Petrobrain, a single-player DCS World video game add-on; nothing here
controls real hardware.

Question: does `gather.landform.window_lines` (trace over the window, judge length and relief on the
whole line, then cut to the 11.1 km cell) recover the lines P0 lost by cutting first, and what trace
pad is enough?

Method: `world-model/tools/measure_wm_m13_gathered_lines.py`. Same 10 centres, tiles and reference as
P0 (`2026-12-28-wm-b21-ridge-window-check.md`), at the 100 m gathering lattice. Reference: 15 km
margin, lines kept over the cell plus 10 km. Every window has the 2 km classify margin.

## Results

| Method | Recall | Precision | Seconds per cell |
|---|---:|---:|---:|
| P0: cut to the cell, then judge | 0.900 | 0.931 | — |
| Judge whole, pad 2 km | 0.930 | 0.938 | 0.10 |
| Judge whole, pad 5 km | 0.938 | 0.936 | 0.15 |
| Judge whole, pad 10 km | 0.937 | 0.944 | 0.26 |

Control (5 centres): with the pad widened to the reference's own window (13 km), 0.995 / 1.000. The
comparison method (stored smoothed geometry against raw cells) therefore costs under 0.5 %.

## Findings

- Judging whole lines recovers most of P0's edge loss: recall 0.90 → 0.94.
- The rest is window extent: a line longer than the window is judged on the part inside it. The
  reference is window-limited the same way, so neither is the truth for very long lines.
- A pad past 5 km buys nothing measurable; 5 km is the default (`LandformSettings.pad_m`).
- Full `process()` on a synthetic cell, store load and write included: about 145 ms. One pass per 5 s
  next to a 1 Hz gather loop.
- A cell is final once 25 km × 25 km around it is gathered (cell plus 7 km). Cells at the edge of the
  20 km gathering swath stay provisional; their lines are stored and tagged.

## Not checked

DCS heights instead of SRTM; in flight.
