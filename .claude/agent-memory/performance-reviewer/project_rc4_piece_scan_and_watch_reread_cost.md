---
name: project_rc4_piece_scan_and_watch_reread_cost
description: RC-4 Stages 2.4-2.6 (136-piece PolyPiece fit, graticule-reader rebuild) -- split_segment's unindexed per-piece scan costs ~2.3s on a 1000-point polyline inside SheetStore's lock; calibrate --watch re-reads the whole picture (~20s) on every click with no per-cell memo. Both NEEDS MITIGATION, measured.
metadata:
  type: project
---

Performance pass, `plans/hq-chart-layers/performance-batch-2.md`, batch RC-4 Stages 2.4-2.6,
`4b31edd5..c27900032e4b4d0c5aa9a88f95cb5cbf65a49f31`. Verdict: NEEDS MITIGATION.

**Measurement setup, reusable for the next RC-4 perf pass**: the real candidate fit (136
`PolyPiece` pieces) loads read-only with `raster_chart_viewer.chartfit.load_fit` via the fitvenv
python (`/tmp/claude-1000/s/762382018130/scratchpad/fitvenv/bin/python`,
`PYTHONPATH=src:tools:../dcs-coords/src`, cwd `raster-chart-viewer/`) -- no live server, no DCS
install needed for `chartfit.py`-level benchmarking. Always run a can-fail probe first (a 1-piece
synthetic fit must time measurably cheaper than the real one for the same call) before trusting
any number from a piece-count-scaling claim -- [[measure-n-before-scaling]].

**`ChartFit._piece_for_xz` is an unindexed O(n_pieces) linear scan**, now over 136 pieces (one per
1x1 lat/lon cell). `xz_to_px` alone is cheap (14.5 us/call measured) but `split_segment` calls
`_piece_for_xz` up to 65 times for its coarse sample plus up to 20 more per seam crossing found --
measured **2.1-3.2 ms per `split_segment` call**, and `sheets.py` `_parse_mark` calls it once per
polyline segment, inside `SheetStore.add_marks`' lock. A 1000-point polyline (`POLYLINE_POINTS_MAX`,
a bound the plan's own "Redraw cost" note says is sized for "the same range as a busy hand
drawing" -- i.e. a real scenario, not a contrived one) costs **2.32 s** of pure Python inside that
lock, stalling any concurrent `GET .../sheets` poll on the same terrain for the same seconds.
Mitigation: index pieces by their own lat/lon cell (or a coarse x/z bucket, given the known west-
edge rotation) instead of scanning all 136 on every sample.

**`fit_chart.py calibrate --watch` re-reads the whole chart picture on every click**, not only at
survey time. `graticule.cell_fits` -> `read_cells` reads every one of 136 cell-parts straight off
the tiles (corners, side walks, cut-following) on every `clicks_revision` change -- confirmed by
reading `read_cells`' own loop (`for cell in sorted(rough): reader.corners(cell) ...`), no cache
between calls. This is a *different* pass from `chartlines.survey_graticule`, which
[[project_rc4_calibration_overlay_cost_shape]] already confirmed is cached per chart/seed/version
fingerprint -- that caching does not cover `cell_fits`, which sits downstream of the survey and is
new in this batch. Module docstring and `raster-chart-viewer/CLAUDE.md` both already state the
cost: ~20 s for Syria 32m. Felt as a ~20 s wait after every calibration click; the plan's own
session cap (60 clicks, [[project_rc4_calibration_overlay_cost_shape]]) bounds the worst case at
~20 minutes of pure waiting in one session. **A cheap memo is worth it**: `read_cells` is already
structured one independent `CellPart` per cell, keyed on that cell's own `(model, 4 edge states)`
-- a single click's override delta touches only a handful of edges, so memoizing per cell on that
key and only re-reading cells whose key changed would turn most clicks into a near-instant
response. Local, reversible, Implementer-level (no Architect escalation needed) -- the only care
needed is picking an invalidation key precise enough that a real change is never silently missed.

**Checked, not assumed, and found clean**: `ChartFit.px_to_xz` (forward-checked inverse, ~360
us/call, ~25x `xz_to_px`'s cost) has zero call sites today (grepped `src/`, `tools/`, `static/`) --
MONITOR only, re-measure if a future stage wires it to a per-click or per-frame cursor-position
feature. `calibration.js redraw()`'s new per-cell verdict-tint quad (136 cells x 4 corners = 544
points/frame) is a trivial addition to the already-reviewed 60,000-point ceiling
([[project_rc4_calibration_overlay_cost_shape]]) -- still MONITOR. The new `PUT
/api/v1/fits/<terrain>/<tier>` route is a one-shot admin write by the offline tool, not a hot path.

**Lesson for the next RC-4 (or any per-cell/per-piece) review**: when a fit format grows from "one
piece" to "one piece per N discovered regions," always re-check every O(pieces) scan's call
frequency against the new N before trusting an old MONITOR verdict -- `_piece_for_xz` itself was
never flagged before U20 because there was only one `AffinePiece` to scan.
