# Review: U20 correction 6 (graticule reader rebuild), HQ sheets fix, PUT /api/v1/fits tier fix

Video game add-on context: this reviews chart-calibration tooling for DCS World's in-game
RasterCharts picture (`raster-chart-viewer`); nothing here touches real hardware.

**Scope reviewed**, per the orchestrator's brief:
1. `b0e03397` -- HQ sheets draw and get their tab on arrival (page/static code).
2. `d098a71b` -- `tier` validation on `PUT /api/v1/fits`.
3. `5264635e` against `43fd9231` -- the rebuilt graticule reader (`tools/graticule.py`), cut-cell
   splitting (`Clip`), `paper_sheets.build_runtime_pieces`, `ChartFit.px_to_xz`, `calibration.py`/
   `calibration.js`, `fit_chart.py`.

Read `plans/hq-chart-layers/plan.md` ("U20 correction 6" and U20-U22), the diffs for all three
commits, the evidence directory (`.../graticule-reader-2026-12-14/final/`: `report.txt`, `f0.png`,
`f1.png`, `fcut.png`, `low.png`, `final.py`), and ran the checks from inside
`raster-chart-viewer/`. Reproduced two of the findings below directly against the real code
(not just by reading) with throwaway scripts under
`/tmp/claude-1000/s/762382018130/scratchpad/review/` (not committed, not part of this report's
deliverable).

**Mechanical checks, all green**: `ruff check`/`ruff format --check` on `src tests tools`;
`mypy --strict src` (14 files) and, since a prior review on this same branch found the committed
gate only covers `src` and the bar had to be re-applied by hand each round
(`.claude/agent-memory/reviewer/feedback_test_only_mypy_bar_erodes_without_rereview.md`),
`mypy --strict` re-run against `tools/graticule.py`, `tools/chartlines.py`, `tools/fit_chart.py`
and the touched test files too (8 files, clean, via the `fitvenv`/`dcs-coords` `PYTHONPATH` the
brief named); `pytest` (385 passed, 2 skipped, 68.6s); `node --test tests/js/*.test.mjs` (325
passed).

## Required Fixes

- **The rebuilt reader lost the chroma-cancelling ink measure the project already proved it
  needs, and gives a confident, wrong corner next to a dark-coloured feature.**
  `tools/graticule.py:132` (`line_hits`, the one primitive every corner search, side-station read
  and tick-follow in the module goes through) and `tools/graticule.py:613` (`_tick_profile`) both
  call `source.window("dark", box)` -- `dark_score` (`tools/chartlines.py:128-131`, "255 minus the
  brightest channel: black ink most, dark colours less"), which has **no chroma term**. This
  project already found, and fixed, exactly this failure mode in the code this rebuild replaces:
  `plans/hq-chart-layers/plan.md`'s own "U20 correction 4" section and
  `raster-chart-viewer/research/2026-12-14-syria-32m-chart-fit.md` both state it as a confirmed,
  load-bearing counterfactual -- "a colored road near the real line wins under raw brightness and
  loses under `black_score`" (the chroma-cancelling measure, `tools/chartlines.py:118-125`:
  `(255-max) - (max-min)`, still defined, still used by other callers in the same file, just no
  longer by the new reader). `graticule.py`'s own module docstring and the plan's "U20 correction
  6" section say nothing about dropping this -- it reads as an oversight, not a considered choice,
  and nothing in the diff re-runs or re-states the counterfactual.

  **Reproduced directly.** The shipped `test_a_pale_coloured_line_beside_the_printed_one_is_not_it`
  (`tests/test_graticule.py:109`) only tries a *pale* decoy (120,170,215), which even a chroma-blind
  measure separates from true ink because its brightness is high. I built the same scene with a
  dark, saturated decoy instead -- `(120, 35, 15)`, a plausible dark reddish-brown road colour,
  darker than many real chart roads -- 24 px from the true corner, everything else identical to
  that test. `read_vertices` locks onto the decoy, not the true corner:
  ```
  true corner:  (1400.0, 1400.0)
  found corner: (1424.67, 1400.38)   # on the decoy, not the true line
  ```
  Because the vote and held-out checks only ever check self-consistency among what the reader
  itself reads, this kind of miss has no internal symptom -- it reports `good`, the same failure
  mode the plan's own "Judge a change by close-ups... not by `good` counts" warning is about.
  Real topographic charts carry roads, tracks and contour lines in exactly this brightness range
  throughout the Syria mosaic, not only near the one cell a synthetic test happens to cover, so
  this is not a cosmetic nit.

  **Fix**: use `"black"` in place of `"dark"` at both call sites (ChartPixelSource and
  ImagePixelSource both already serve a `"black"` layer generically via `_layer_of`, so this is a
  same-shape swap, not a new mechanism), and add a dark-saturated-decoy test alongside the existing
  pale one so this specific counterfactual stays defended going forward, the way it was before this
  rebuild.

- **`_at_border` (`tools/graticule.py:749-757`) checks one lon value too many, in a way that can
  flag a chart-edge corner as a border when nothing real sits across it.**
  ```python
  row = cell[0] + (1 if corner[0] else -1)
  across = [(row, lon) for lon in (cell[1] - 1, cell[1], cell[1] + 1)]
  ```
  The two cells actually incident on this corner's vertex, on the far side of the parallel, are at
  lon `cell[1] + corner[1] - 1` and `cell[1] + corner[1]` -- two values that depend on `corner[1]`.
  The code instead always uses `cell[1] - 1, cell[1], cell[1] + 1`, which is the union of *both*
  corners' own correct sets plus one value that touches neither. At an interior vertex this does
  not change the answer (the real neighbour, if present, is always in `across` either way), but at
  the edge of the surveyed data -- where the real neighbour is genuinely absent -- the extra,
  unrelated value can still be `in self.rough` (surveyed, just two lon-steps away, nothing to do
  with this vertex) and not `in own`, which is exactly the condition the function reads as "another
  sheet's cells lie across."

  **Reproduced directly** by calling the method in isolation:
  ```
  rough = {(0,10), (0,11), (-1,11)}       # (-1,10) genuinely absent: chart edge
  vertices[(0,10),(0,0)] = Vertex(cells={(0,10)})  # only this cell touches the vertex
  _at_border((0,10), (0,0)) -> True        # should be False: nothing real is across
  ```
  Downstream, in `corners()`, a wrongly-`True` border means a corner that was already read
  correctly can be overridden by a tick-derived placement and its parallel side marked `hidden`
  (treated as belonging to a neighbour sheet, no longer read for this cell) whenever that
  tick-derived placement disagrees with the correct one by more than `BORDER_TICK_PX` (6 px) --
  i.e. it degrades exactly the mosaic-edge cells the plan's own "Known limits" section already
  flags as weakest, for a reason that has nothing to do with an actual border.

  **Fix**: build `across` from the vertex's own two adjacent lon values,
  `cell[1] + corner[1] - 1, cell[1] + corner[1]`, not `cell[1] - 1, cell[1], cell[1] + 1`.

- **No test exercises a column-axis cut (`Clip(axis=0, ...)`).** `Clip`, `detect_cuts`,
  `_cut_fraction`, `_cell_range` and `_piece_region` (`paper_sheets.py`) are all explicitly written
  generic over axis (`detect_cuts`'s own docstring: "generic row/col scan, nothing
  Syria-specific"; `Clip.axis: 0 = x, 1 = y`), but every test that exercises cut-cell splitting --
  `test_a_cut_cell_is_read_once_per_side_of_the_cut`, `test_a_cut_chart_converts_both_ways_on_both_
  sides` (`tests/test_graticule.py`), the calibration/paper_sheets clip-parsing tests -- only ever
  builds a row cut (`axis=1`), because that is the one cut the real Syria chart happens to have.
  The `axis=0` branches (`_cut_fraction`'s `u, v` swap, `_keeps_start`'s `px_at(0.0, 0.5)` arm,
  `_piece_region`'s `near`/`far` assembly for a column) are never run by anything shipped.

  Per this role's own prior finding on this same branch
  (`.claude/agent-memory/reviewer/feedback_untested_branch_correct_but_uncovered_is_still_a_
  required_fix.md`): a deliberately-designed, documented branch with zero automated coverage is a
  required fix even when hand-verification shows it behaves correctly today. I did verify it by
  hand -- adapted the shipped row-cut test to a column cut (mirrored crop/paste geometry, same
  tolerances) and confirmed both `read_cells`'s own model prediction and the full
  `build_runtime_pieces` -> `ChartFit` round trip (`px_to_xz`/`xz_to_px`) reproduce the true,
  shifted ground position on both sides of the cut, same tolerance as the shipped row-cut test.
  It is correct today; it should not depend on my one-off check to stay that way.

- **`_cell_samples` (`src/raster_chart_viewer/paper_sheets.py:1371-1373`) now duplicates
  `edge_is_seam`'s exact expression instead of calling it**, where this diff changed it from
  `is_seam = edge_is_seam(edge.key, states)` to the inlined three-line equivalent. `edge_is_seam`'s
  own docstring, three lines above where it is pasted (`paper_sheets.py:285-295`), says it is "the
  one definition `_cell_samples` reads for which side's samples a cell may use... so the two can
  never silently disagree" -- a claim the code no longer structurally backs: the two expressions
  agree today only because the duplicate was copied correctly, not because anything enforces it.
  `FIT_EXEMPT_SEAM_EDGES` is still in scope at that point in the same module -- nothing stops
  `_cell_samples` from calling `edge_is_seam(edge.key, states)` directly, as it did before this
  diff. Trivial one-line fix; flagged as required because the invariant it breaks is explicitly
  documented as load-bearing elsewhere in the same file.

## Optional Refinements

- `calibration.py`'s `_clip` (lines 324-333) bounds `lo`/`hi` against `max(size)` for both axes
  rather than `size[clip.axis]` specifically -- e.g. an `axis=0` (x) clip can claim `hi` up to the
  image's *height* even though it names an x-extent. Not a security issue (`math.isfinite` already
  applies via `_finite`, covered by `test_parse_results_refuses_a_bad_clip`'s own NaN case, and
  this endpoint is the offline desk tool's own LAN-only boundary, not internet-reachable) -- just
  looser than it needs to be. (optional)
- `tools/graticule.py` is a new module that introduces a large batch of new threshold constants
  (`RIDGE_MIN`, `CORNER_*`, `STATION_*`, `GOOD_MEDIAN_M`, etc.) without the sibling module's own
  "Tool-side constants: the tuning loader exists only in body-layer" disclaimer
  (`tools/chartlines.py:86-88`). Harmless -- raster-chart-viewer's own `CLAUDE.md` already states
  "No Petrovich behaviour depends on this," so the tuning-mechanism rule does not bite here either
  way -- but a one-line note would match the convention the sibling module already set, and would
  have made it obvious this was a deliberate choice rather than (as with the `dark`/`black` swap
  above) a silent one. (optional)
- A cut cell's two parts can each independently produce a `requested_click` for an unread corner
  (`graticule.cell_fits`'s `ask = requested_click(...)` runs once per part). Not confirmed to
  actually duplicate in practice and likely harmless (idempotent, same label) if it does -- worth a
  glance next time a real cut-affected cell needs a click, not a blocking concern now. (optional)

## Evidence considered

- `tools/fit_chart.py`'s `cmd_build_fit`/`cmd_calibrate_once`/`_calibrate_watch_loop` wiring of
  `graticule.cell_fits`/`build_runtime_pieces` read clean; `Clip`/`skew` round-trip through the
  calibration-results JSON and the build-fit JSON correctly, including the clip-validation/NaN
  boundary tests in `test_calibration.py` and `test_chartfit.py`'s folded-inverse test for the
  `px_to_xz` round-trip-forward-check fix (good test: constructs a piece whose inverse is a
  constant, confirms it is rejected unless the round trip actually lands back where it started).
- `calibration.js`'s "worse part wins" merge for a cut cell's two tinted halves
  (`VERDICTS.indexOf(cell.verdict) > VERDICTS.indexOf(same.verdict)`) is correct given
  `VERDICTS = ["good", "needs_click", "bad", "no_data"]`, and is tested
  (`calibration.test.mjs`'s new test, both orderings).
- `b0e03397` (HQ sheets drawing) and `d098a71b` (tier validation) are both small, focused,
  correctly tested fixes -- the tier fix in particular matches the exact sibling-route pattern
  (`_handle_tier_info`) this role's own memory already flagged as the thing to check
  (`.claude/agent-memory/reviewer/feedback_new_route_must_match_sibling_routes_terrain_tier_
  validation.md`), and its tests cover the literal and percent-encoded backslash-traversal
  primitives plus a NaN `accept_median_m`. No issues found in either.
- Read the evidence directory's `report.txt` (136 cell parts, 113 good, 23 flagged, 0 bad, matches
  the plan's own stated numbers) and all four images (`f0.png`, `f1.png`, `fcut.png`, `low.png`):
  crossings away from the cut and away from marked seams land tightly on the printed graticule;
  the cut-row close-ups (`fcut.png`) and minute-tick overlays (`low.png`) line up with the printed
  ticks at every longitude checked; the one cell the report names as worst (32N 39E, below the cut)
  visibly shows the kink the report describes, not a reader error. This is consistent with the
  plan's own claims for the *specific crossings this evidence happens to cover* -- it does not
  clear the `dark`/`black` finding above, because none of these close-ups happen to cross a
  dark-coloured road, and the failure mode would not show up in a `good`-count or navaid-median
  summary either (the plan's own "Judge a change by close-ups... not by `good` counts" rule, which
  is exactly right, but these particular close-ups do not touch the case this review found).

## Verdict

NEEDS REVISION

The `dark`/`black` regression is the one that matters most: it is a previously-found-and-fixed
defect, reintroduced silently, that produces exactly the "confident, wrong" result this review was
asked to check for, with no internal symptom in the held-out stats or verdict counts. The other
three are real but narrower (`_at_border`'s bug needs an edge-of-survey-data coincidence to bite;
the missing axis=0 test covers code that is, today, correct; the `edge_is_seam` duplication is
currently harmless). None of the four touch `b0e03397` or `d098a71b`, which stand on their own.

## Review Confidence

Full read of all three commits' diffs and every touched source file in commit 3 (`graticule.py` in
full, the full `paper_sheets.py`/`chartfit.py`/`calibration.py` diffs, `fit_chart.py`'s diff).
Spot-checked rather than fully read: `tools/chartlines.py`'s and `tools/fit_chart.py`'s *unchanged*
surrounding code (read enough to confirm call sites and removed-code cleanliness, not re-reviewed
end to end -- out of this review's stated scope, which names correction 6's files specifically).
Two findings were verified by direct reproduction against the real code, not just by reading; the
other two were verified by reading plus, for the axis=0 gap, a direct hand-test of the
behaviour it leaves uncovered.
