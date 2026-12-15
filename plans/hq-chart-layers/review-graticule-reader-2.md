# Review: RC-4 review fixes for the graticule reader (second pass)

Video game add-on context: this reviews chart-calibration tooling for DCS World's in-game
RasterCharts picture (`raster-chart-viewer`); nothing here touches real hardware.

**Scope reviewed**: `c2790003` against `eebb0451` only -- the Implementer's response to
`plans/hq-chart-layers/review-graticule-reader.md`. Read the full diff (`tools/graticule.py`,
`tools/chartlines.py`, `src/raster_chart_viewer/{calibration,paper_sheets}.py`,
`tests/test_graticule.py`, `plan.md`/`implementation.md`/`CLAUDE.md`/`RC-4.md`/`RC-B10.md`), and
`plans/hq-chart-layers/plan.md`'s "U20 correction 6" section in full. Reproduced the four required
fixes and probed the two unasked-for additions (`LineHit.ink`/the `_vote` blackness term,
`_settle_doubled_meridians`/`_meridians_at`) directly against the real code with throwaway scripts
under `/tmp/claude-1000/s/762382018130/scratchpad/review2/` (not committed, not part of this
report's deliverable). Also read the independent hold-out evidence in
`/home/sg/Code/rc4-calibration-hold-2026-12-12/graticule-reader-2026-12-14/final2/`
(`report.txt`, `b39.png`, `ink.png`, `m39.png`, `ticks.py`, `final.py`) against the real installed
Syria chart.

**Mechanical checks, all green**: `ruff check`/`ruff format --check` on `src tests tools`;
`mypy --strict src` (14 files, main venv); `mypy --strict` re-run against `tools/graticule.py`,
`tools/chartlines.py`, `tools/fit_chart.py` and the touched test files (7 files, clean, via the
`fitvenv`/`dcs-coords` `PYTHONPATH`); `pytest` (392 passed, 2 skipped, 74.3s); `node --test
tests/js/*.test.mjs` (325 passed).

## The four required fixes: all confirmed done, and effective

1. **`dark` -> `black`.** Both call sites (`line_hits`'s `source.window("dark", box)` and
   `_tick_profile`'s) now read `"black"`. The whole `"dark"` layer/`dark_score` is removed outright
   (`Layer` literal, `_layer_of`, `ImagePixelSource.__init__`), not left dangling --
   `grep -rn '"dark"\|dark_score'` over `src tools tests` finds nothing left. **Reproduced the
   original review's exact failing case** (dark reddish-brown decoy `(120, 35, 15)`, 24 px from the
   true corner, `rough(off=(22.0, 0.0))`): old code found `(1424.67, 1400.38)` on the decoy; this
   code finds `(1400.5, 1400.5)`, on the true corner. The shipped test now parametrizes the pale
   decoy plus two dark/saturated ones (`(120, 35, 15)`, `(90, 20, 25)`), so this stays defended.
2. **`_at_border`.** Rebuilt exactly as asked: `across = [(row, lon - 1), (row, lon)]` from
   `lon = cell[1] + corner[1]`, replacing the old `cell[1]-1, cell[1], cell[1]+1` union. The shipped
   `test_only_a_cell_across_the_same_crossing_makes_a_border` reproduces the review's own isolated
   repro (chart-edge cell not falsely flagged as a border; a genuine neighbour-across-the-boundary
   cell still is) and passes.
3. **Column-axis cut test.** `test_a_cut_cell_is_read_once_per_side_of_the_cut`,
   `test_cells_away_from_the_cut_stay_whole` and `test_a_cut_chart_converts_both_ways_on_both_sides`
   are now parametrized over `axis` (0 = column, 1 = row). Confirmed the column case genuinely
   exercises `paper_sheets.py`'s axis=0 branches named in the original finding
   (`_cut_fraction`'s `u, v` swap, `_piece_region`'s `near`/`far` assembly for a column): the
   round-trip test calls `build_runtime_pieces`/`ChartFit`, which runs `_dense_cell_samples`/
   `_piece_region` with the real `Clip(axis=0, ...)` -- not only `graticule.py`'s own cut-splitting,
   which the original finding was careful to note was already correct, just untested.
4. **`_cell_samples` calls `edge_is_seam(edge.key, states)` again**, not the inlined duplicate.
   Confirmed by reading the diff; the single-source-of-truth claim in `edge_is_seam`'s own
   docstring is structurally true again.

All three optional refinements from the first review were also applied (not required, but worth
noting since `implementation.md` claims it and I checked): `calibration.py`'s `_clip` now bounds
`lo`/`hi` against `size[axis]`, not `max(size)`; `graticule.py` picked up the sibling module's
"Tool-side constants" disclaimer; `cell_fits`'s `ask = requested_click(...)` now only fires for the
first part of a cut cell (`part.clip is None or part.clip.lo == 0.0`), so the two parts of a cut
cell can no longer both request a click.

## The two unasked-for additions: ink preference in `_vote`, and `_settle_doubled_meridians`

Both are sound. I tried to break each with adversarial synthetic charts and could not, beyond one
pre-existing, unrelated limitation and one narrow, unverified gap -- both below as optional, not
required.

**Ink/blackness in `_vote`** (`LineHit.ink`, `worth`'s `ink = median(...)/blackest` term): the
normalisation bounds its contribution to at most one vote-equivalent, so it can only break a
genuine vote-count **tie** between candidates -- exactly what the docstring claims ("A road can run
straight through a crossing and be seen by all four cells, but the graticule is printed in
black"). I confirmed this bound directly: building a 2-2 tie between the true line and a same-ink
decoy at varying distances (0, 3, 7, 9, 11, 14 px) across the full gap of the shipped
side-by-side-sheets test, the true line wins every time, including when the decoy and true line are
both near-maximum ink. I also confirmed a **pre-existing, unrelated** limitation is still there and
not fixed by this change: a decoy of the *same* ink colour, seen by *more* cells than the true line
(e.g. the true line occluded in 2 of 4 cells, a same-black decoy seen in all 4), still wins outright
on vote count -- `votes` differs by a full point, which `ink`'s bounded contribution cannot
overcome. This is the existing "most cells see" design (`_vote`'s own docstring), not something the
ink term was meant to or could fix, and it predates this commit (the same decoy would have won
before, on vote count alone, regardless of colour) -- not a regression, just a limit worth knowing
about if the Syria chart ever develops heavier occlusion than it has today (`report.txt` shows no
sign of it: only `"...no minute ticks..."` doubts anywhere, no `"sees a different line"`).

**`_settle_doubled_meridians`/`_meridians_at`**: tested across the whole 0-14 px gap of the shipped
two-sheet scenario (not only the shipped test's two endpoints, `start` in {0.0, 14.0}) -- `start` in
{0.0, 3.0, 7.0, 11.0, 14.0} all resolve every cell to its own true line to within 0.5-1 px. Added a
black decoy line exactly between the two true sheet lines (at the gap's midpoint, same ink as both)
-- still resolves correctly, because the tick-derived `x` (from `self.walk`, independent of this
function's own line-finding) sits close enough to the true line that the decoy, wherever it lands,
is never nearer. Interplay checked and clean:
- **With `_at_border`/`corners()`**: the two mechanisms key off different axes (`_at_border` off the
  *parallel* (row) side at a corner; the settle fix off the *meridian* (column) side), and
  `_settle_doubled_meridians` only ever rewrites a `Vertex`'s x, keeping `cells`/`read` unchanged, so
  `_at_border`'s own `self.vertices[cell, corner].cells` read is unaffected.
- **With cuts**: `self.walk`'s cut-stopping only applies when the walk's own axis matches a cut's
  axis; the tick-walk this function uses runs along the *row* axis (to read a mate's parallel), so a
  *row*-axis cut (Syria's only cut, at row 24576) cannot interfere with it structurally, regardless
  of distance. A *column*-axis cut coinciding with a doubled-meridian boundary is not exercised by
  any test and not something the real Syria chart has (its doubled meridian is at 39E, its cut is a
  row), so I did not chase this further -- noting it as a documented gap, not a defect.
- **With chart edges / real data**: the independent hold-out evidence's `b39.png` (every ~0.25 deg
  along 39E, red = west sheet's own fit, green = east's) shows the markers landing on their own
  distinct printed line at every row checked, including several crossed by a dark road or a stream
  right next to the meridian; `ink.png`'s close-ups (purple labels, teal rivers, brown roads,
  contour squiggles right across several crossings) all land both markers tightly on the true
  crossing. `report.txt`'s own cell counts (`136 {'good': 111, 'needs_click': 25}`) match
  `plan.md`'s stated numbers exactly.
- One thing I could not clear either way: `_meridians_at`'s cross-cell consensus
  (`all(any(abs(q-x)<=VOTE_PX for q in xs) for xs in seen)`) is vacuously true when a vertex's
  `one_side` group has exactly one cell (possible at a sheet's outer edge row/column), since there
  is then only one list to agree with itself, and `own = max(lines)`/`min(lines)` picks by extremal
  position rather than by any "this is really the sheet's own" signal. I tried twice to construct an
  actual misread this way (a same-colour decoy between the two sheets' lines, with only one cell in
  the group) and failed both times -- the tick-derived `x` this function compares against is itself
  accurate enough that the true line stayed nearest regardless of how "own" got assigned. I'm
  flagging the logical gap because I found it by reading the code, not because I demonstrated it
  misreads anything; see Optional Refinements.

## Required Fixes

None.

## Optional Refinements

- `_meridians_at`'s consensus check is a no-op when a doubled-meridian vertex's `one_side` group has
  exactly one cell (plausible at a sheet's outer edge), and `own` is then picked by extremal
  position with no cross-cell corroboration at all. I could not construct an actual misread (two
  attempts, both resolved correctly via the independent tick-derived `x`), and nothing in the real
  chart's report or images shows a symptom. Worth a short note in the module docstring or a test the
  next time this function is touched, not a blocker now. (optional)
- The vote-count-majority limitation in `_vote` (a same-colour decoy outvotes a partially-occluded
  true line) predates this diff and is not something the ink term was meant to fix. Not actionable
  without a concrete chart location where it bites -- `report.txt` shows none today. (optional)
- `graticule.py`'s module docstring's point 1 still says "dark straight lines" in a couple of
  places (`line_hits`'s own docstring: "Dark straight lines running along...") after the dark/black
  rename; harmless (the word is being used generically, not as the removed layer name) but a stray
  word to tidy next time that function is touched. (optional, cosmetic)

## Evidence considered

- `report.txt` (real Syria 32m run): `136 {'good': 111, 'needs_click': 25}`, matching `plan.md`'s
  own stated numbers exactly; no `"sees a different line"` doubts anywhere, consistent with no
  undetected vote conflict in the shipped run.
- `report.txt`'s own "meridian jog"/"parallel jog" tables (from `chartlines.py`'s rough *survey*
  stage, `CrossingJog` -- not `graticule.py`'s fine reader) show large jogs (up to ~60 px) exactly
  at the cells bordering the marked `p32`/`p36` seams. I chased this as a possible sign of an
  un-fixed parallel-axis counterpart to the meridian-doubling bug, but it turned out to be the
  *input* that correctly told the survey these rows are seams in the first place -- the fine
  reader's own held-out stats for those same cells (10-30 m median, consistent with the rest of the
  "needs_click" set) show no such magnitude, and the parallel-border case has its own, pre-existing
  mechanism (`_at_border` + `_phase`'s tick-walk) that the plan's "Corners at a paper border are
  placed by the ticks" sentence already describes -- this commit's new mechanism is additionally
  needed only for the *meridian* case, which did not have an equivalent before.
- `b39.png`, `ink.png`, `m39.png`: visual confirmation on the real chart, as above.

## Verdict

APPROVED

## Review Confidence

Full read of the commit's diff and every touched source file in full (`graticule.py` in full,
`paper_sheets.py`/`calibration.py`/`chartlines.py` diffs, `test_graticule.py`'s diff in full,
`plan.md`/`implementation.md`/`CLAUDE.md`/roadmap additions). All four required fixes and both
unasked-for additions verified by direct reproduction against the real code (not only by reading),
including against the real installed Syria chart's own evidence images and report. The one
remaining open item (`_meridians_at`'s single-cell consensus gap) is reported as unverified by
design -- two reproduction attempts failed to turn it into an actual misread, and I did not spend
further time trying to force it, since nothing in the real evidence suggests it bites today.
