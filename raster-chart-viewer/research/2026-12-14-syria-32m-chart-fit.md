# Syria 32 m chart fit -- what the numbers say about accuracy, and what the navaid check actually measures

2026-12-14. Findings from building and gating the first real chart<->DCS fit for Syria's 32 m
tier (plan Stage 2/2.4b/2.5, [[RC-4]]; `plans/hq-chart-layers/plan.md` U20/U21;
`plans/hq-chart-layers/implementation.md` "Stage 2.4 experiment" through "Resumed, 2026-12-14").
Every number below is traceable to `implementation.md`'s own session log, cited inline. **This is
a desk-tool finding, not a claim about Petrovich** -- no Petrobrain crew behaviour depends on this
chart viewer (`CLAUDE.md`, "What this is"). Petrobrain is a hobby add-on for the DCS World
flight-simulation video game; nothing here controls real hardware.

## Summary

- **124 1-degree cells, 107 `good`**, built into 124 runtime pieces with 0 skipped
  (`build-fit` on the live per-cell survey, DCS 2.9.32.30490 -- "Stage 2.5 live setup, main loop").
- **Per-cell graticule held-out residuals fit to ~23 m** (median of medians; the "Real-data check"
  pass measured median of medians 23.1 m, p90 of medians 36.1 m, max of maxes 178.8 m across every
  cell with a held-out side) -- this is where the fit's own accuracy claim rests (U21).
- **Navaid gate, 19 beacons on 8 sheets: median 663 m, max 1735 m.** Fails U6's original 100 m /
  200 m bar; **passes** U21's revised bar (median <= 1000 m, max <= 2000 m, >= 12 navaids on >= 4
  sheets, no sheet's own navaids all missing the same way by >= 500 m and >= 0.7 of their mean
  miss) -- re-scored 2026-12-14, no sheet shifted, nearest is `1_1` at 0.65 of the shift limit.
- **Damascus (ABD, DAM, DAL) all miss ~700 m toward 108-118 degrees** -- consistent enough to look
  systematic, but on a 7-navaid sheet that does not trip the shift check on its own. Open question,
  below.

## Correction, 2026-12-14 (debugger pass): "~23 m" was never chart-wide

The 23 m figure above is real but **only where the held-out check actually scores a side against
its own real samples** -- it is structurally blind to a non-seam whole-degree corner shared by two
cells through *different* 1-degree edges of the same meridian/parallel line, each independently
intersecting its own two sides and landing somewhere else with no seam anywhere between them. The
first live desk check after this run found exactly that: 24 such corners disagreeing 150 m-1.9 km,
including one (33N 35E) a cell's own held-out check still called `good`. Fixed as U20 correction 3
(`chartlines.crossing_measurements`, folded into each side's own regression rather than overriding
a computed corner after the fact); full account `plans/hq-chart-layers/debug.md`, summary
`plans/hq-chart-layers/implementation.md` ("Debugger pass, 2026-12-14").

**Re-measured after the fix**: verdict counts **107 good / 17 needs_click / 0 bad -> 88 good / 36
needs_click / 0 bad** (the drop is mostly cells that read `good` only because a handful of real
samples happened to agree with a now-superseded corner -- a new desk check,
`chartlines.corner_quality_report`, is what catches that, and did: 98 non-seam corners checked,
median disagreement 61 m, 23 still over 150 m, 5 over 500 m, chart-wide, after the fix). The navaid
gate numbers below (median 663 m / max 1735 m) are **unaffected by this fix** -- re-scored at
712 m / 1751 m after it, confirming "Why the navaid gate is only a coarse check" below: that
residual is dominated by ED's own chart-vs-beacon placement, not the graticule fit. **So read every
"~23 m" below as "within what the held-out check could see, as of 2026-12-14's first run" --
the per-cell graticule fit's real chart-wide accuracy is the corner-disagreement number above, not
this one.**

## Why a single per-sheet affine failed

The plan's original design (Stage 2, `solve`/`accept`) fit one 6-parameter affine per paper sheet.
A main-loop experiment on the live clicks (`implementation.md`, "Main-loop experiment after Stage
2.4", 2026-12-11) leave-one-line-out held out each sheet's own affine and measured:

| sheet | held-out median | held-out max |
|---|---|---|
| 36-40N 29-32E | 108 m | 317 m |
| 36-40N 32-39E | 146 m | 496 m |
| 32-36N 39-42E | 118 m | 4.4 km |
| 32-36N 30-32E | 206 m | 6.3 km |
| 32-36N 32-39E | 227 m | 1.2 km |
| 36-40N 39-42E | 910 m | 1.8 km |

Even the largest sheets, with hundreds of control points and the off-grid near-Cyprus border
correctly modelled as a seam, could not hold one affine better than about 110-230 m. The reading:
**the paper itself is warped within a sheet, not just across sheet seams** -- a single 6-parameter
transform cannot represent that distortion regardless of how well the sheet assembly and seam
detection are done. This motivated U20: a per-1-degree-cell fit (a Coons/transfinite patch over
each cell's own four measured bounding lines), with the paper sheet kept only as seam bookkeeping.
The per-cell fit's held-out numbers (23 m median, above) are roughly 5-10x tighter than the best
per-sheet affine achieved, confirming the within-sheet-warp diagnosis rather than just moving the
same error to a smaller box.

## Why the navaid gate is only a coarse check, not a measure of fit accuracy

U6's original gate bar (100 m median / 200 m max) was written assuming a navaid gate validates the
*fit*: tap where a navaid symbol prints, compare against DCS's own `beacons.lua` position, and the
miss is the fit's error. The first live run (`implementation.md`, "Stage 2.5 navaid gate, first
live run") instead found:

- 19 navaids on 8 sheets missed by a **median of 663 m, max of 1735 m** -- several times U6's bar.
- The misses **point every way** (mean vector only 188 m against a ~700 m spread), so this is not
  one systematic shift of the fit that a correction could remove.
- The per-cell graticule fit, measured independently, holds to ~23 m over the same area.

Since the fit itself is accurate to ~23 m (graticule) but the navaid taps disagree by up to 1735 m
in no consistent direction, the gap is almost certainly **where the printed 1:1M chart places a
navaid symbol against where DCS actually places that beacon** -- a discrepancy in Eagle Dynamics'
own data, not in this fit. AKR is the extreme case: printed about 7 km from the DCS TACAN position.
Airfield/runway positions were considered as an alternative check and rejected for the same reason
(DCS places airfields off their real-world positions; user, 2026-12-12) -- neither can serve as
ground truth for the fit.

**So (U21): the navaid gate is kept as a coarse plausibility check (did the fit land in roughly the
right place, is any one sheet's error one-directional rather than scattered), not as the accuracy
claim.** The accuracy claim is the per-cell graticule held-out residual instead, since that is
measured against DCS's own coordinate system end to end (via `dcs_coords`) rather than against a
printed chart symbol of uncertain provenance.

## Open question: Damascus

ABD, DAM and DAL (three navaids on the Damascus-area sheet) all miss in the same direction, ~700 m
toward 108-118 degrees -- the one miss pattern among the 19 taps that looks systematic rather than
scattered. The sheet carries 7 navaids total, which is enough that the three agreeing with each
other and the other four not is itself informative, but not enough to trip U21's shift check
(>= 3 navaids missing the same way by >= 500 m and >= 0.7 of the mean miss -- `1_1`, the nearest
sheet to tripping it, sits at 0.65). Left open by the user 2026-12-12 (*"hold the map calibration.
Write finding down and leave to wait. We will come back to this."*) pending a decision on whether
to investigate further (a local sheet-area correction, a re-tap, or acceptance as more of the same
DCS-vs-real-world navaid discrepancy seen project-wide).

## Correction, 2026-12-14 (implementer pass): reading each corner directly, and what it actually changed

U20 correction 3 above still *extrapolated* a corner from each side's own fitted chord -- folding
a measured point into the regression moves where that chord lands, but the corner is still wherever
the refit chord happens to end up, never literally "where the chart prints the crossing." The
`corner_quality_report` after correction 3 still found 23 of 98 non-seam corners over 150 m (5
over 500 m, worst 1156.8 m).

**U20 correction 4** (`chartlines.read_corners`/`paper_sheets.resolve_corners`, replacing
correction 3's mechanism outright) reads each cell's own corner directly from the chart -- a
dark-ridge search along that cell's own two sides, reusing the existing chroma-cancelling
`black_score` (confirmed load-bearing: a colored road near the real line wins under raw brightness
and loses under `black_score`) -- then groups cells sharing one paper sheet at a vertex and votes.
Full account: `plans/hq-chart-layers/implementation.md`'s matching dated section.

**The corner reading itself is verified sound.** Of 102 interior whole-degree crossings (every one
with all 4 surrounding cells present), 99 resolve to a directly measured, cross-cell-consistent
position and the other 3 fall back cleanly to an existing click -- zero are left with neither. The
navaid gate, re-run against a fit built from this correction, actually **improved**: median 663 m
-> **525 m** (max 1735 m -> 1812 m, essentially unchanged, consistent with "Why the navaid gate is
only a coarse check" above -- that residual is still dominated by ED's own chart-vs-beacon
placement).

**Chart-wide per-cell `good` count is not a fair summary of this fix, and reads as a severe
regression if quoted alone: 88 -> 16.** The held-out check only ever predicts one side of a cell
from its other three -- it was tolerant of the *old*, loosely-extrapolated corner because that
corner moved together with whatever the cell's own real samples implied. A corner now pinned to
where the chart actually prints it does not have that property: on a random, unbiased 20-cell
sample, the single-scalar bow term the Coons patch refits against real samples near that pinned
corner came out with **median |bow| 651 m, max 5734 m -- against the old mechanism's own 109 m /
448 m on the identical 20 cells, from the identical real samples.** That is not noise; it is the
model being asked to reach a now-correct endpoint it previously was allowed to approach loosely.
**This is reported, not resolved, here** -- whether the per-cell verdict bars or the single-bow
model itself should change now that corners are genuinely pinned is an open, architectural
question, not something changed unilaterally by this pass (`CLAUDE.md`'s "Never loosen the U20
bars" stands: nothing here loosens them, cell counts are simply a worse match for a bar written
around the old corner model).

## Limits

- This is one terrain (Syria) and one tier (32 m) with one surveyor's clicks -- not yet checked
  against a second terrain or a second person's taps.
- The per-cell graticule residual is an *honest* held-out estimate (each side predicted from the
  other three, never from itself), but it is still built from the same chart picture and the same
  measured lines as the fit it checks; it cannot catch an error common to the whole printed chart
  (a uniform projection mismatch, for instance) the way an independent ground-truth source would.
- The navaid gate, as discussed above, mixes fit error with ED's own chart-vs-beacon discrepancy
  and cannot separate the two from 19 points on 8 sheets.
- A fit is a measurement of Eagle Dynamics' own chart pictures and is never committed to this
  public repository (U12) -- this note's numbers are the only durable record of this run; the
  underlying clicks/results/fit are machine-local (`<state-dir>/`, gitignored).

## Correction, 2026-12-14 (Implementer pass, U20 correction 5): "corner reading is verified sound" was premature, and the chart picture itself is cut

The correction above's own "the corner reading itself is verified sound" is withdrawn as stated.
The user checked the shipped reader against the picture directly and found it landing on the wrong
printed line at several named vertices (37N 32E off by 2463 m, 36N 34E by 1595 m, down to ~344 m at
31N/33N 39E) -- not a genuine jog, a defect in the reader. Root cause and fix: the search already
found several ranked candidate peaks per axis but discarded all but the single top-scoring one
before the cross-cell vote ever ran, so a tick row, a road, a grid line or the wrong sheet's line
could win with nothing left to recover with; full account `plans/hq-chart-layers/plan.md`'s dated
"U20 correction 5" note. Re-verified by close-up render against the real chart picture at every
flagged vertex (not against a past "99 of 102" count, which this pass's own prior-seeding detour
showed can itself be computed from an unreliable comparison baseline) -- the restored
multi-candidate vote now lands on the real printed line at every one checked.

**A second, independent defect: the chart picture is genuinely cut.** At image row 24576 (exactly
3/4 of the mosaic's 32768 px height), the picture above and below does not join -- meridians across
the full width step sideways by tens of px, and content is printed twice (the letters "VB" visible
on both sides of the row). Found by a generic whole-mosaic discontinuity scan
(`chartlines.detect_cuts`, every `CUT_SCAN_STEP_PX` candidate on both axes, scored by how much
larger a candidate's own above/below jump is than nearby control offsets'): row 24576 scores 1.94
by this tool's own method (the evidence directory's own hand-written prototype scan measured 1.69
for the same row with numpy, and <=1.09 for every other candidate on either axis); nothing else on
either axis clears `CUT_MIN_SCORE`. The cut crosses 13 cells across row 32N-33N (lon 29-41,
`chartlines.cells_crossing_cut`) -- no single smooth per-cell patch can fit a cell straddling it,
independently of anything the corner-reading fix changes. **This is a genuine defect in Eagle
Dynamics' own chart image, not a seam, not a corner-reading bug, and not something this tool can
repair without a per-side-of-the-cut geometry this pass did not build** (scoped out on
cost/benefit, `plans/hq-chart-layers/plan.md`'s own note has the reasoning). The cut is now
detected and recorded with every survey (`Survey.cuts`) and named in `calibration_report`'s own
output, so it is visible rather than silently producing a wrong fit for those 13 cells.

## Correction, 2026-12-14 (U20 correction 6): the section above is also superseded

"The restored multi-candidate vote now lands on the real printed line at every one checked" did not
hold: 37N 32E was still 2463 m off. The reader was rebuilt (`tools/graticule.py`) and the cut cells
are now split. What is known about the Syria 32m picture itself:

- **Minute ticks** stick out on one side of every whole-degree line, about 57.9 px per minute of
  latitude (longitude: times cos(latitude)). The scale varies by up to about 0.8% between sheets and
  sides of the cut.
- **The cut** at row 24576 is the only one. Meridians 33E-41E step sideways by -40 to +59 px across
  it, and up to 1.2 minutes of ground is printed twice. The ticks drift 2-3 px in the last few
  minutes above it.
- **At paper borders** the two sheets' parallels lie up to 26 px apart.
- **Local distortions** of 5-10 px are common; the largest is meridian 39E just below the cut, about
  25 px over 8 km.

Accuracy of the resulting fit and the verdict counts: `plans/hq-chart-layers/plan.md`, "U20
correction 6".
