# Stage 2c gate, run 2 -- U8 grid-square method, navaids only (DCS World video game add-on)

2026-12-10. Scope: `plans/hq-chart-layers/plan.md` Stage 2c, re-measurement per U7 (navaids only --
VOR/VOR_DME/NDB/TACAN, no airfield discs/ARPs/ILS) and U8 (one local affine per navaid, fit from its
own printed 10km UTM square's 4 corners, rather than gate run 1's single global/per-sheet affine
over the whole ~1000km mosaic). **Stage 2d/2e are out of scope for this run**, same as run 1.

## Verdict: **INCONCLUSIVE** -- not FAIL

Run 2's own code (`chartfit_solve.fit_local_grid_square`, `fit_chart.py local-gate`) executed
end-to-end against the real installed chart and produced a verdict object:

```
median 1373.6 m exceeds 100.0 m; max 10790.1 m; n_points=12, n_sheets=7
```

**This number is not trustworthy and is not reported as the gate's answer.** U8's method reports
each local fit's own residual at its 4 corners as a built-in sanity check -- "should be tens of
metres" (plan). Instead, every one of the 12 surviving navaids' corner residual came out between
**304 m and 2154 m** (table below) -- two orders of magnitude over what a correctly-identified
square's own least-squares fit should show. A large corner residual means the 4 points fed to
`fit_affine` are **not actually 4 corners of the same square** -- at least one was mislocated, most
likely onto a neighbouring grid line or an unrelated teal-coloured chart feature (confirmed directly
for one case, below). The method's math is sound and tested; **its corner-locating step, run fully
automated, is not reliable enough to trust the numbers it produced.** Run 2 is therefore
inconclusive, not a second data point against the chart -- the opposite problem from run 1 (which
failed for a diagnosed, understood reason: a single affine cannot track real `tmerc` curvature over
1000km). This run fails for a measurement reason, not a geodesy reason.

## What was built (complete, tested, reusable for a corrected re-run)

- `chartfit_solve.bearing_deg` and `chartfit_solve.fit_local_grid_square` (+ `LocalGridFit`) --
  the per-navaid local-affine math: fit one affine from a square's 4 corners, report that affine's
  own corner residual, map the navaid's printed pixel through the inverse to a predicted DCS x/z,
  and return the residual vector (dx, dz, magnitude, bearing) against the beacon's real x/z. 8
  synthetic unit tests (`tests/test_chartfit_solve.py`), covering the zero-residual case, a known
  offset's magnitude/bearing in both axes, a perturbed-corner sanity check, and the `>=3` corner
  requirement.
- `fit_chart.py local-gate` -- the operator subcommand: for each navaid point (its own measured
  chart px), computes its containing UTM 10km square from the *beacon's own exact DCS position*
  (`containing_utm_square` -- never from where the chart prints the symbol, which is the question
  being tested), refines each corner's chart px via the existing teal-grid centroid search
  (`refine_centroid`/`is_teal_grid`, the same method `refine` uses elsewhere in this tool), fits the
  local affine, and reports the gate verdict (reusing `chartfit_solve.gate_verdict`, U6) plus an SVG
  of residual vectors. A corner's search window is seeded **relative to the navaid's own measured
  px**, through only the linear (scale/rotation) part of a rough global affine -- never that
  affine's absolute translation, which gate run 1 already found drifts with distance from its own
  anchor points. This refinement was necessary (see "Problems found"): seeding from the raw global
  affine's absolute prediction missed every corner's search window outright.

## Data: 12 navaids, 7 sheets, corner residuals all >100x the expected "tens of metres"

Picked by eye from DDS crops (same method as every other control point in this plan), decoded from
the real installed terrain (`/mnt/f/Games/DCS World/Mods/terrains/Syria/RasterCharts/rasterCharts.zip`,
read-only); chart imagery and the crops themselves are not committed (root `CLAUDE.md`).

| navaid | type | sheet | corner residual (median, m) | residual vector (m) | bearing |
|---|---|---|---|---|---|
| ALEPPO | VOR_DME | 1_2 | 1869 | 1404 | 141° |
| GAZIANTEP | VOR_DME | 1_2 | 2154 | 2111 | 88° |
| DEIR_EZ-ZOR | VOR_DME | 1_3 | 1325 | 557 | 135° |
| PALMYRA | AIRPORT_HOMER/NDB | 2_2 | 964 | 1439 | 255° |
| LATAKIA | VOR_DME | 1_2 | 599 | 1009 | 276° |
| KONYA | TACAN Chan 88 | 0_0 | 1258 | 633 | 55° |
| DIYARBAKIR | TACAN | 0_3 | 404 | 539 | 65° |
| KHALDEH (Beirut) | VOR_DME | 2_1 | 307 | 484 | 166° |
| DAMASCUS | VOR_DME | 2_2 | 1191 | 2189 | 240° |
| BENGURION | VOR_DME | 3_1 | 1677 | 1344 | 222° |
| RAMAT DAVID | VORTAC | 2_1 | 504 | 1618 | 6° |
| ROSH-PINA | VOR_DME | 2_1 | 1770 | 10790 | 282° |

TURAIF (VOR_DME, chart VORTAC Chan 108) **dropped**: at a 150px corner search window, no teal grid
line was found near its predicted `nw` corner -- same failure class as the rest, just one window
step earlier. 12 of 13 originally-measured navaids survived to a (not-yet-trustworthy) number; 0
were excluded for any reason other than this corner-location failure.

Every navaid above also carries the same confidence flags recorded during symbol-picking, unrelated
to this run's own failure: ALEPPO/GAZIANTEP/DEIR_EZ-ZOR/TURAIF are clean, well-isolated printed
symbols (high confidence); LATAKIA/PALMYRA are moderate (some surrounding clutter); KONYA (TACAN
substituted for the VOR_DME box, which could not be isolated), DIYARBAKIR, KHALDEH, DAMASCUS,
BENGURION, RAMAT DAVID and ROSH-PINA are all cases where the printed navaid symbol sits on or
immediately against the airfield's own disc, with no separately isolable point (own finding, see
below) -- lower confidence on the *symbol* pixel, separate from this run's *corner* problem.

![residual SVG](stage2-gate-report-run2.svg)

## Problems found during measurement

**1. The printed teal UTM grid is frequently far weaker or entirely absent in one axis, confirmed
by direct pixel measurement, not inference.** Investigating why GAZIANTEP's corner search failed
even at a generous ±900px window: a 1800x1800px crop centred on its own confirmed disc anchor shows
**one** strong horizontal teal band (up to 524 matching pixels across 1800, ~29% coverage) but
**no** vertical band above ~5% coverage anywhere in the same crop -- the strongest candidate columns
(~90-95 matches) sit in a cluster at the crop's edge that does not recur at any plausible 10km
spacing and is more consistent with an unrelated label box or real hydrography feature than a grid
line. Gate run 1's own report already named "DXT5 compression erasing thin graticule lines at
specific spots" as a *spot* problem; this run found the **column-axis teal grid specifically can go
missing over an area wider than a single corner search window**, which is a more severe version of
the same underlying issue (thin single-pixel ink surviving block compression poorly), and it
differs by navaid -- ALEPPO's own corners were found cleanly within a 90-150px window, GAZIANTEP's
were not findable even at 900px.

**2. A found "crossing" is not proof it is the *right* crossing.** `refine_centroid`'s weighted
centroid of every teal-classified pixel in a window will happily average together an unrelated teal
feature (a stream, a green-tinted vegetation patch with enough blue channel, a label box edge) with
or instead of the true grid line, and returns a confident-looking number regardless. The corner
residuals in the Data table above -- 300-2150 m, where the method's own math implies "tens of
metres" for a correctly-identified square -- are the symptom of exactly this: `fit_local_grid_square`
did its job correctly on the 4 points it was given; the 4 points were not reliably 4 corners of one
square. **A large corner residual is therefore a useful, almost free diagnostic that something fed
to a local fit is wrong, and the gate should refuse to report a verdict from a run where it is large
in aggregate** (added as the read above, not as new code -- `local-gate`'s own report carries
`corner_residual_median_m`/`corner_residual_max_m` per navaid specifically so a reader does not have
to re-derive this).

**3. The anchoring fix was necessary, not optional.** Seeding each corner's search window from the
rough 7-point global affine's raw prediction (applied to the corner's own absolute DCS x/z) missed
the true corner outright for the very first navaid tried (ALEPPO), because that affine's own
residual at its 7 fit points is already 310-2340 m (computed directly, not assumed) -- consistent
with gate run 1's finding that the global affine's error grows with distance from its anchor points.
Re-seeding relative to the navaid's own already-measured px, through only the affine's linear part,
fixed this for most navaids (11 of 13) within a 150px window, which is itself evidence the *linear*
(scale/rotation) part of a crude global affine stays locally usable even when its absolute
translation does not -- useful for a future attempt's corner seeding, separate from today's actual
blocker (problem 1/2 above).

## What this means for the plan

**Stage 2c is still not gated, by either method tried so far.** Run 1 failed for a model reason (one
affine cannot track real projection curvature over 1000km); run 2's own model is right-sized for the
geodesy, but its fully-automated corner location is not trustworthy as built, and 12 points is too
few to spend the remaining time hand-verifying 48 individual corner crops without a planning
decision first. Two different paths forward, not decided here:

1. **By-eye corner verification**, as the plan's own method already says ("verified by eye on
   crops") -- `local-gate`'s automated search stays as the *seed*, same convention as `refine`
   elsewhere in this tool, and an operator reads a crop per corner before trusting it. Costly in
   people-time (48 crops for today's 12 navaids), but the one path with a known, already-proven
   reliability (every navaid *symbol* position in this and the prior run was picked this way).
2. **A different, more robust automated locator** -- band-density detection (a candidate row/column
   must span a large fraction of the search window's width/height, not just accumulate enough
   classified pixels somewhere in it) rather than a plain weighted centroid, which the Gaziantep
   investigation above suggests would correctly *reject* a corner search rather than silently
   averaging in noise -- but does not fix the underlying column-axis erosion problem, so would still
   leave some navaids undecidable.

Either way, **the gate's own built-in corner-residual check (problem 2, above) is worth keeping
regardless of which locator comes next** -- it is what caught this run's own numbers as untrustworthy
before they could be reported as a geodesy finding.
