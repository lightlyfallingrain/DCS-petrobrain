---
name: project-rc4-paper-sheet-calibration
description: RC-4 chart fit (2026-12-11) -- RasterCharts 32m mosaics are stitched paper sheets with seam jogs up to 1.5 km, so any chart<->DCS fit must be per paper sheet; "sheet" is overloaded three ways; hybrid click calibration design
metadata:
  type: project
---

The Syria 32m RasterCharts mosaic is made of separately placed paper sheets, each about 2° of
latitude tall. Their seams lie on whole-degree graticule lines and jog by up to 46 px (about
1.5 km). No single projection fits the whole mosaic: the best held-out result was 286 m median and
10.6 km max (gate run 4). The fit has to be per paper sheet.

**Why:**
- Four gate runs failed before the sheet structure was found.
- The scratch line localiser was lost on a reboot. Measurement code that a decision rests on has
  to be committed.

**How to apply:**
- Any chart fit (the RC-B5..B7 terrains, the 64m tier) starts by measuring the seams.
- The word "sheet" means three different things here, so keep them apart in code:
  - DDS sheets (8192 px blocks, `chartfit_solve.sheet_id_for_px`);
  - paper sheets (`PaperSheet`, `P01…`);
  - HQ sheets (`sheets.py`).
- The design (plan "Stage 2, revised (U10/U11)"):
  - automation does the per-sheet affine on a shared projection shape;
  - the user's clicks cover only seam corrections and anchor crossings, about 20-40 for Syria;
  - the offline tool runs in WSL and talks HTTP to the Pillow-only Windows server;
  - the fit is stored in the gitignored state dir (U12).

Related: [[hq-chart-layers-fit-gate-and-lib-seam]].
