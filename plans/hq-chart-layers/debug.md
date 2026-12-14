### Debug Report

Context for every reader: Petrobrain is a hobby add-on for the DCS World flight-simulation video
game. The "fit" discussed here is a chart<->DCS pixel mapping for a desk tool (`raster-chart-viewer`,
RC-4); nothing in this report controls real hardware, and no Petrovich crew behaviour depends on it.

### Observed Issue

The Syria 32 m chart fit (U20, per-1-degree-cell Coons patch) is wrong by up to ~1.9 km at some
whole-degree graticule crossings, while the affected cells still read `good`. First found as a
desk check after RC-4 Stage 2.6/U20 correction 2 shipped (`implementation.md`, "Desk check, first
look", 2026-12-14): close-ups of the gate images showed rings visibly off the printed crossing at
33N 40E (~1.2 km), 33N 35E (~700 m), 32N 41E, 33N 39E, 33N 41E, 38N 33E; and 24 non-seam corners
(shared by up to 4 cells with no seam between them) disagreed by 150 m-1.9 km. 104 cell sides rest
on 3 samples or fewer and still read `good`; but `m35:32` (one of the two meridian edges meeting at
33N 35E) had 10 samples and was still ~700 m wrong at its own north end, so sample count alone did
not explain it.

### Hypothesis

A non-seam whole-degree corner is computed by `_cell_corners` as the intersection of a cell's own
two adjacent `EdgeCurve` chords (U20 correction 2: never either chord's own extrapolated endpoint
alone). This is sound *within one cell*, but a corner is shared by up to 4 cells, and the *other*
side of that corner belongs to a **different 1-degree edge** of the same continuous
meridian/parallel line (e.g. `m35:32`, south of 33N, vs. `m35:33`, north of it) -- fit from an
entirely separate set of samples. Nothing enforces agreement between these two independent
far-field chords at the shared endpoint, so an OLS extrapolation that is subtly biased (because its
own samples stop short of the crossing's own ink clutter -- labels, ticks, seam jogs) can still fit
its own real samples tightly while landing the corner somewhere else. The held-out check
(`_predict_side`, used by `_verdict_for_cell`) only ever predicts one side of a cell from that same
cell's *other three sides* -- it can never see a disagreement between two different cells, so a
cell built from a biased chord that happens to fit its own data well reads `good` regardless.

### Evidence

- **Visual**: cropped the gate images (`gate/sheet0.png`/`sheet1.png`, evidence directory) around
  33N 35E and 33N 34E. 33N 35E's fitted ring sits ~700 m east of the true printed crossing (a small
  jog/notch feature sits right where the ring lands); the adjacent 33N 34E crossing, with a similar
  nearby jog, is correctly centred -- the error is a specific fit defect at that corner, not a
  generic rendering or notch-interpretation issue.
- **Data**: re-surveyed the real chart via `fit_chart.py calibrate --once` against the installed
  DCS (read-only) into a scratch cache (never committed -- U12). Inspected the raw survey's own
  `ends` data (`chartlines.near_crossing_point`, a short-segment, local re-localisation right next
  to each crossing, computed for jog/seam detection but never fed into the position fit) at corner
  (33, 35): 3 of the 4 incident edges (`p33:34`, `p33:35`, `m35:33`) had a `measured=True`
  near-crossing estimate clustering tightly (x: 13524-13528, y: 23313-23315, ~4 px spread); the
  4th, `m35:32` -- the exact edge named in the bug report -- had **no** near-crossing estimate at
  all (its own local re-localisation genuinely failed there). This is specific, non-heuristic
  evidence that the fix should prefer a direct, local measurement over a far-field chord whenever
  one exists, and leave a corner alone when it does not.
- **Isolated before/after comparison**: built a harness (`compare_fit.py`, scratch) that runs
  `chartlines.build_results` twice against the identical cached survey and real clicks -- once
  importing git `HEAD`'s `paper_sheets.py`, once importing the working-tree edit -- to separate the
  fix's own effect from natural survey-regeneration noise.
- **A first fix attempt was proven unsafe by this same harness before being shipped**: picking,
  per corner per axis, whichever of the two candidate edges had more samples, and overriding the
  cell's computed corner with their intersection. Real-data verdicts went **107 good / 0 bad ->
  57 good / 54 needs_click / 13 bad**. Root-caused to cell (30, 36): its own `west` edge had `bow:
  -0.0368` (near-straight, matching its own 11 real samples) before the change; after, one of its
  two corners was silently replaced by an unrelated neighbour edge's estimate while the *other*
  corner still came from the edge's own data, creating an internally inconsistent chord; refitting
  `bow` against the same 11 real samples through this new, tilted chord gave `bow: -78.7061`, which
  then failed its own held-out check catastrophically. Sample count is not a reliable proxy for "is
  this edge's own position correct" -- it happened to work for the one diagnosed case and was
  destructive in general.
- **A second fix attempt (averaging near-crossing points, full 2-D) was also measurably worse**:
  blending a corner's meridian and parallel near-crossing candidates as full `(x, y)` points mixed
  each candidate's well-measured across-the-line component with its own less-reliable
  along-the-line one. Real-data good count: 107 -> 41 on the first version (one corner, (31, 31),
  moved 25 px further from where the base model and both parallel candidates already agreed, by
  blending in one bad meridian-axis estimate); 107 -> 65 after splitting the axes (x from meridian
  candidates, y from parallel candidates only) but *before* separating the fit input from the
  held-out input (below).
- **A third issue, found only by re-running the real pipeline, not by the unit tests**: injecting
  the measured crossing straight into `_cell_samples`' own returned list polluted the held-out
  check, because that same list is also the held-out check's ground truth
  (`fit_cells`'s `held_errors_px` loop). A corner the fix had legitimately moved then showed up as a
  "residual" against its own old position -- not a real chart-ink discrepancy, but the correction
  itself, double-counted as an error. This is the actual root cause of the remaining 107 -> 88 good
  count after the final fix (confirmed by cross-referencing: every regressed cell has either a
  side with very few real samples, or a bow shift of 2-8 px consistent with the small, expected
  perturbation of adding one virtual sample to an already-fitted chord -- never a wild blow-up like
  the first attempt).

### Fix Applied

`chartlines.crossing_measurements(survey, states)` (new): for every whole-degree corner, pools
`near_crossing_point`'s own measurement from whichever of the (up to 4) incident edges are not a
seam there (`edge_is_seam`, the one definition also used by `paper_sheets.fit_cells`) and have one
at all -- **x from the meridian candidates only, y from the parallel candidates only**, a
`measured=True` candidate preferred over the extrapolated fallback whenever one exists on that
axis. Omitted for a corner missing an axis entirely, or where every incident edge is a seam.

`paper_sheets.fit_cells` (changed): accepts a new `measured_crossings` parameter (default none, so
every existing caller/test is unaffected). For each side, if its own edge is not a seam and a
measured crossing exists at either of its own two ends, that point is added **only to the input of
`fit_edge_curve_px`'s regression** (`fit_pts`), never to `samples[side]` itself -- `samples[side]`
stays real-data-only because it is also what the held-out check (`held_errors_px`) and
`curves[side].n_samples` (how much real data a side has, read by `_cell_corners`'s own fallback
logic and the `n_sides >= MIN_USABLE_SIDES` gate) are built from. `_cell_corners` itself is
unchanged from U20 correction 2 (its intersection logic was never the problem; the problem was
upstream, in what each side's own chord already believed about its endpoint before intersecting).

`edge_is_seam` (renamed from `_edge_is_seam`, made public): now read from both `paper_sheets.py`
and `chartlines.py`, so the two modules can never define "is this edge a seam" differently.

### Verification

- Two regression tests on synthetic data (`tests/test_paper_sheets.py`):
  `test_fit_cells_measured_crossing_pulls_a_biased_corner_toward_truth` -- two cells sharing a
  corner through four distinct, non-shared edges, one cell's pair drawn from a model shifted 640 m
  east of the true one; without `measured_crossings` the two cells' corners disagree by exactly
  640 m (both internally self-consistent, both `good`); with it, the biased cell's corner moves
  meaningfully closer to the true one (and the already-correct cell is not pulled away).
  `test_fit_cells_measured_crossing_never_applies_across_a_seam` -- the same shape, but both edges
  at the corner marked `seam`: the correction must not apply, and the corner stays at its
  uncorrected, biased position. Both fail without the fix (reverting `paper_sheets.py` to the
  pre-fix version makes the first assert a 0 m pull and the corner distance assertion in the
  second moot since there is nothing to apply).
- Four more unit tests on `chartlines.crossing_measurements` (axis separation, `measured=True`
  preference, seam exclusion, omission when one axis is entirely missing) and two on
  `corner_quality_report` (disagreement + measured-gap computation; seam-corner exclusion) --
  `tests/test_chartlines.py`.
- Full before/after real-data comparison (`compare_fit.py`, scratch, never committed): **107 good
  / 17 needs_click / 0 bad -> 88 good / 36 needs_click / 0 bad.** Every one of the 8 originally-named
  bad corners improved (two now clear 150 m: 33N 41E 1886 m -> 52 m, 33N 40E 1069 m -> 90 m; the
  rest dropped substantially but stay honestly flagged: 33N 35E 705 m -> 298 m, 31N 33E 701 m ->
  439 m, 31N 31E 906 m -> 517 m, 31N 36E 899 m -> 497 m, 36N 35E 814 m -> 666 m, 38N 33E
  716 m -> 694 m). Zero `bad` cells before and after.
- New `chartlines.corner_quality_report` run chart-wide against the real, fixed fit: 98 non-seam
  corners checked, median disagreement 61 m, 23 still over the 150 m bar, 5 over 500 m (full
  numbers and the worst-30 list: `implementation.md`'s new section).
- `navaid-gate --report` re-run against the fixed fit on a scratch server with a copied state dir
  (never the live viewer): still **PASS**, median 712 m / max 1751 m (vs. 663 m / 1735 m before --
  materially unchanged, as expected since this check measures ED's chart-vs-beacon placement, not
  the graticule fit); Damascus (ABD 712 m@108 deg, DAM 664 m@113 deg, DAL 766 m@118 deg) unchanged
  from the open question already on file.
- Visual spot-check: close-up PNG crops decoded directly from the real (read-only) DCS chart tiles
  for the 15 worst remaining corners (scratch, never committed). 33N 35E (the originally-diagnosed
  corner): all 4 cells' own rings now sit tightly on the printed crossing. 38N 33E and 36N 35E: one
  cell's own ring is still visibly off the true intersection while the other 2-3 cluster on it --
  confirms these are real, not an artefact of the disagreement metric.
- All checks green: `ruff format --check`/`ruff check` (src, tests, tools), `mypy --strict src`
  (14 files), `mypy --strict` on the touched tools via the `fit` dependency venv (4 files), full
  `pytest` (357 passed, 2 skipped -- the 2 are the pre-existing fitvenv-pytest-version skips noted
  in the dispatch), `node --test tests/js/*.test.mjs` (324 passed, unaffected -- no JS touched).
- No debug instrumentation left in the committed diff; every chart image, click, result, fit and
  points file used for verification stayed under `/tmp/.../scratchpad/`, never this repository.
