---
name: rc4-sample-count-corner-heuristic-unsafe
description: raster-chart-viewer's per-cell corner fit -- "pick the better-measured neighbour edge" sounds safe but silently detaches a side's two corners from its own chord, blowing up bow; fixed by folding a direct measurement into the regression instead
type: project
---

RC-4's per-cell chart fit (`paper_sheets.py`, Coons patch over 4 `EdgeCurve`s) hit a bug where a
non-seam whole-degree corner, shared by up to 4 cells through 4 *different* 1-degree edges of the
same continuous meridian/parallel, disagreed by 150 m-1.9 km between cells with no seam between
them -- undetectable by the held-out check, which only ever predicts one side of a cell from that
same cell's other three sides.

**First fix attempt, proven unsafe on real data before shipping**: for each corner, pick whichever
of the two candidate edges (per axis) has more `n_samples`, intersect the two winners, use that as
the corner for every cell sharing it. This regressed real-data verdicts 107 good/0 bad -> 57
good/13 bad. Root cause: a side's own `a_px`/`b_px` are its OWN chord's two ends; silently replacing
ONE of them with an unrelated neighbour edge's estimate while the OTHER still comes from the side's
own regression detaches the two corners from the fitted line between them. Refitting `bow` against
the side's own real samples through this now-tilted chord can blow up wildly (one case: bow went
from -0.04 to -78.7) and fail its own held-out check catastrophically. **Sample count is not a
reliable proxy for "this edge's own position is correct"** -- it worked by coincidence for the one
diagnosed case and was destructive in general.

**Second attempt, also measurably worse**: average a corner's available direct measurements
(`near_crossing_point`, already computed for jog detection) as full 2-D points. This blends a
meridian's own well-measured across-the-line (x) component with its own less-reliable
along-the-line (y) one, and vice versa for a parallel -- real data: one corner moved 25 px *further*
from where the base model and other candidates already agreed. Fix: average x from meridian
candidates only, y from parallel candidates only, never across kinds.

**Third issue, found only by re-running the real pipeline (unit tests passed throughout)**:
injecting the direct measurement into the same sample list the held-out check scores against makes
the correction look like a held-out failure (comparing a corner against its own superseded
position, not real chart ink). Fix: feed it into the regression's own input only, keep the
held-out check's ground-truth list real-data-only.

**General lesson**: when a per-unit fit is validated by a held-out check scored *within that same
unit* (here: one cell's three other sides), the check is structurally blind to disagreement
*between* units that don't share a side (here: two cells sharing only a corner). A fix that touches
shared geometry needs its own before/after real-data comparison -- `ruff`/`mypy`/`pytest` passing
is not evidence the fix is safe; only re-running the actual pipeline and diffing verdict counts
caught both unsafe attempts here. Full account: `plans/hq-chart-layers/debug.md`,
`implementation.md`'s "Debugger pass, 2026-12-14" section.
