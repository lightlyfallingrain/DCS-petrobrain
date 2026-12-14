# Stage 2b/2c gate report -- Syria 32m chart fit (DCS World video game add-on)

2026-12-10. Scope: plan `plans/hq-chart-layers/plan.md` Stage 2b (grid fit) and 2c (DCS-feature
gate), stopping at the gate per U1/U6. **2d (feature-anchored correction) and 2e (`write` the final
fit) are explicitly out of scope for this run** -- see "Verdict" below for why 2d would not even be
reached if it were in scope.

## Verdict: **FAIL**

```
median 5061.5 m exceeds 100.0 m (U6 bar: median <= 100 m, every point <= 200 m)
n_points = 9, n_sheets = 5
max_m = 9017.9 m
```

Measured against the **9 disc-centroid control points** (see "Data" below for why these are the
primary evidence, separate from a 3-point supplementary set). The fail margin is **~50x the median
threshold and ~45x the max threshold** -- not a borderline case.

![residual SVG](stage2-gate-report.svg)

## Data

### Fit-role points (Stage 2b): 7 graticule crossings, 5 sheets

Hand-picked whole-degree lat/lon graticule crossings, read from the chart's own printed labels
(`38N`/`40E` etc.), DCS x/z via `dcs_coords.wgs84_to_dcs`, chart px by eye from a magnified,
grid-labelled crop (`±2-5 px`, one `±5px` flagged below):

| id | lat,lon | chart px | sheet | px uncertainty |
|---|---|---|---|---|
| DIYARBAKIR_38N_40E | 38,40 | (27951.0, 6184.4) | 0_3 | 100 m |
| SANLIURFA_38N_39E | 38,39 | (25212.0, 6080.0) | 0_3 | 100 m |
| KONYA_38N_33E | 38,33 | (8774.0, 5663.0) | 0_1 | 100 m |
| INCIRLIK_37N_35E | 37,35 | (14109.0, 9425.0) | 1_1 | 120 m |
| ALEPPO_36N_37E | 36,37 | (19592.0, 13021.0) | 1_2 | 160 m (less certain tick vs. true line) |
| DAMASCUS_33N_36E | 33,36 | (16516.0, 23403.0) | 2_2 | 100 m |
| DEIR_EZ_ZOR_35N_40E | 35,40 | (28076.0, 16576.0) | 2_3 | 100 m |

**This is a much thinner sample than the plan's aspirational "~80 graticule + hundreds of UTM
crossings"** -- by-eye/semi-automated picking against real DXT5-compressed tiles has real friction
(see "Problems found" below), and 7 points across 5 of 16 sheets is what this session's time budget
produced. `cmd_solve`'s stratified holdout, honestly run, had only one sheet (`0_3`) with >=2 points
to hold anything out from -- **n_holdout=1**, not a statistically meaningful split. Reported anyway,
as asked:

```
global affine, trained on 6 points, held out 1 (sheet 0_3): residual 2991.7 m
per-sheet model: falls back to the same global affine everywhere (no sheet has the
  MIN_POINTS_PER_SHEET_PIECE=4 required for its own piece); same 2991.7 m
chosen: "global" (per-sheet offered no improvement, as expected with this few points/sheet)
```

That single held-out point's ~3000 m error is the same order of magnitude as the 2c gate residuals
below -- an internal cross-check that the large gate failure is a property of the **global-affine
model itself**, not an artifact of which features it is checked against.

### Acceptance-role points (Stage 2c): 9 primary + 3 supplementary, 5 sheets

**Primary (9 points, disc-centroid symbols):** reused the Stage 2a investigator's own
already-measured, reproduced-locally airfield-disc centroids (`raster-chart-viewer/research/
2026-12-10-chart-fit-recon.md`) for Aleppo, Gaziantep, Incirlik, Adana, Latakia, Mezzeh, Palmyra,
Deir ez-Zor, plus one new measurement (Konya, same navy-centroid method, 2563 matched px, high
confidence) -- each matched to its DCS AIRPORT_HOMER beacon entry via
`world-model/tools/export_chart_control_features.py`, which reuses (not re-derives)
`world-model`'s own `dcs_data.beacons.parse_beacons_lua` and `build.ingest_beacons._RUNWAY_SYSTEMS`
pairing logic -- per the main loop's mid-task note, these are the same beacon entries WM-M5's
airfield layer already derives, provenance `derived_from_dcs_beacons`. **Damascus International
excluded** (flagged in 2a: its beacon match is a nearby VOR/DME, not the airport's own ARP).

**Supplementary (3 points, open-circle navaid symbols, lower confidence, not part of the verdict
above):** Aleppo/Gaziantep/Latakia's own VOR_DME-type beacon, matched to the chart's printed
navaid circle rather than the airfield disc. Kept separate because:

- Residuals here are **larger still** than the disc points at the same airfields (13.1 km / 12.2 km
  / 4.8 km vs. the discs' 1.9 km / 5.1 km / 2.0 km), and their residual *vectors* point in a
  different, roughly opposite, direction within sheet `1_2` (discs: +x/+y i.e. SE; navaid circles:
  +x/-y i.e. NE) -- inconsistent enough with the disc-based pattern in the same sheet that averaging
  them in would have obscured, not strengthened, the primary signal.
  Reported as its own 3-point subset instead of silently included or silently dropped.

**Combined (12 points, both sets, for completeness):**

```
median 5930.8 m exceeds 100.0 m; max 13073.9 m; n=12, n_sheets=5
```

Reported for completeness; the 9-point disc-only figure above is the one to act on.

Per-sheet breakdown (9-point primary set):

| sheet | n | median | max |
|---|---:|---:|---:|
| 1_2 (Aleppo, Gaziantep, Latakia) | 3 | 2004.7 m | 5061.5 m |
| 1_1 (Incirlik, Adana) | 2 | 4481.6 m | 6800.1 m |
| 2_2 (Mezzeh, Palmyra) | 2 | 8204.6 m | 9017.9 m |
| 1_3 (Deir ez-Zor) | 1 | 7383.9 m | 7383.9 m |
| 0_0 (Konya) | 1 | 2276.0 m | 2276.0 m |

## Coherent or irregular? (U1)

Mixed, and on balance closer to **irregular** than coherent, which matters because U1 only lets 2d
(feature-anchored correction) in on a *coherent* offset:

- **Sheet `2_2` (Mezzeh, Palmyra) is coherent**: residual vectors point 20.5 deg and 16.3 deg
  (same general SE direction, close magnitudes 231 px / 282 px).
- **Sheet `1_2` (Aleppo, Gaziantep, Latakia) is loosely coherent**: 58.7 deg, 41.4 deg, -12.6 deg --
  same rough quadrant for two of three, the third (Latakia, on the coast) points a different way.
- **Sheet `1_1` (Incirlik, Adana) is irregular by the plan's own definition**: these two airfields
  are only ~13 km apart, yet their residual vectors point in **near-opposite x-directions**
  (Incirlik: -74 px/+199 px; Adana: +50 px/+45 px) -- this is exactly the plan's phrase for the stop
  branch, *"changes direction within a few km."*

Given one of five sheets already shows the irregular signature, and the overall magnitude is ~50x
over the U6 bar regardless of which way the coherence read goes, this does not license proceeding to
2d even setting aside that 2d was out of scope for this run.

## Why this fails: expected, not a defect

A single 6-parameter global affine is being asked to approximate Syria's true `tmerc` projection
across a mosaic roughly 1000 km wide. `wgs84_to_dcs` is exact (confirmed to 0.03 m,
`dcs-coords/CLAUDE.md`); the error is entirely in flattening that projection's real curvature and
meridian-convergence behaviour into one straight-line map. A back-of-envelope check on two grid
points at the same latitude 38N (Diyarbakir 40E, Sanliurfa 39E, ~88 km apart along that parallel)
found their **column (longitude) agreement excellent** (actual 2739 px vs. geometric 2741 px
expected -- 2 px off) but their **row (latitude) disagreement large** (104 px = 3.3 km, in a
direction consistent with real meridian convergence this far from the Syria projection's central
meridian, not a picking error). That is a real property of the map, and it compounds over the
500-1000 km this mosaic spans -- consistent with the 2-9 km gate residuals measured above, and with
the investigator's own Stage 2a note already flagging "offset grows roughly with distance from
anchor" using a cruder, independent method.

## Problems found during measurement (useful for a future attempt)

- **A reused helper script's color classifier produced a false-positive navaid pick.** The Stage 2a
  investigator's own `find_blobs.py` had a search box for "ALEPPO_navaid" that, on inspection,
  actually matched a teal aqueduct line, not the dark-ink navaid circle (both can pass a loose
  "dark, blue-leaning" color test). Caught because the resulting gate residual (17.1 km) was a
  visible outlier even against this session's already-large error floor; the pixel pick was
  re-measured from the actual circle (dark-olive ring outline, not navy fill -- a different
  color family from the filled airport disc) and the residual dropped to 13.1 km, still an outlier.
  **Lesson for next time: a combined "VOR DME-NDB" chart symbol and its DCS-side beacon entries do
  not obviously correspond 1:1** -- Aleppo's own AIRPORT_HOMER and VOR_DME beacons are ~1.4 km apart
  in DCS, but the measured chart symbol sits ~12.7 km from the disc in printed-px terms once
  converted via this fit; this was not resolved this session and is flagged rather than guessed at.
- **DXT5 block compression can erase a thin 1px graticule line at specific locations** (first
  noticed at Diyarbakir: a `r<90,g<90,b<90` classifier found zero matching pixels directly along a
  visually-obvious vertical line both above and below the true crossing). Worked around by reading
  the crossing off a magnified, grid-labelled crop by eye rather than trusting automated centroid
  refinement at that spot.
- **Not every visible color-matched run of pixels along a line is the line itself** -- a tick mark
  perpendicular to a graticule line, a few px long, can look identical to the full-width line in a
  narrow search window (seen once at Incirlik: a short horizontal tick was initially mistaken for
  the main `37N` parallel, corrected by widening the view to see where the line actually continues
  across the whole crop).

## What this means for the plan

Per U1, this result is consistent with the plan's own anticipated "irregular" outcome: *"~100 m
everywhere is not reachable without a dense warp."* This run stops here, as instructed -- no 2d, no
`write`. The control-points files used for this gate (`seed_points.json`, `acceptance_points.json`,
the various crop/search scratch images) are **scratch-only**, outside the repo
(`/tmp/claude-1000/s/762382018130/scratchpad/chartfit/`), and were never committed, per the plan's
rule that `fits/syria-32m.points.json` is Stage 2e's to create.
