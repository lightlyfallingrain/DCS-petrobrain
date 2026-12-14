# Stage 2c gate run 4 (U9 global chart-projection fit) — progress note, interrupted

**Date:** 2026-12-11. **Context:** Petrobrain is a hobby add-on for the DCS World flight-simulation
video game. This is the Syria 32m RasterCharts fit (DCS in-game chart content).
**Status:** interrupted (the user's machine was shutting down). There is no gate verdict and no
navaid numbers. Validation of U9 *as specified* was run, and it **fails**; the evidence is below.
The navaid gate was not run (the brief says stop if validation fails).

## Headline finding: the 32m mosaic is a stitch of separately placed paper sheets

A single projection plus one affine over the whole mosaic (U9 as written) cannot reach the bar.
The cause is that the mosaic is built from paper sheets of roughly 2° latitude, each placed
separately. The black graticule lines **jog where they cross a sheet seam**, and the seams lie on
graticule lines.

- **Meridian jogs (x, px; 1 px ≈ 32 m), across parallels:** at 36°N: −22 (34°E), −7 (36°E),
  −20 (37°E), −11 (38°E), **+46 (41°E)**. At 38°N: −14.5 (32°E), +10 (34°E). At 32°N: −13 (32°E),
  **−24 (39°E)**. At 34°N: +9 (36°E), +11.5 (39°E). At 33/35/37°N: mostly ≤ 4 px, so no seam there.
- **Parallel jogs (y, px), across meridians:** 35°E: −23.5 (38°N), −22 (34°N), −9/−8 (33/32°N),
  +12 (31°N). 37°E: +24 (35°N), +26 (31°N). 32°E: −10 (38°N), +11 (37°N).
- This is visible by eye at the Aleppo 36N/37E crossing (chart px ≈ 19590, 13078). The meridian
  sits at x≈19588 above the parallel and x≈19573 below it, and the background tint changes across
  36°N. The coarse overview shows tint blocks that match these seams.

Measured by `jogs.py` (scratch, see below) on `survey1.json`. Each jog is the difference of the
measured line offset in the first segment on either side of a crossing.

## Models tried, and the numbers

Control data comes from automated sub-pixel line localisation. For each short segment of a predicted
line (≈200 px), the method builds a directional profile of a "black ink" score and takes the
peak, refined by centroid. A segment is accepted only if it has contrast > 25, one dominant peak,
a FWHM below 8 px and ≥ 75% coverage along the segment.

- **Black graticule (whole-degree meridians/parallels), `survey1.json`:** 2,586 segments,
  **1,839 accepted**. This is a 1-D cross-line sample each.
- **Teal UTM 100 km lines (zone 36 west of 36°E, zone 37 east; ±0.05° away from zone edges),
  `teal0.json`:** 3,240 segments, **494 accepted**. Used only as **independent held-out data**,
  never fitted.

| model (fitted to all 1,839 black samples) | shape | rejected | fit median / p90 | leave-one-DCS-sheet-out median / p90 / max | teal (independent) median / p90 / max |
|---|---|---|---|---|---|
| LCC, 1 standard parallel + affine | lat₁ = 35.64° | 49 | 406 / 1,036 m | **528 / 1,501 / 11,401 m** | **353 / 1,244 / 1,779 m** |
| Transverse Mercator + affine | lon₀ = 39.10° | 45 | 233 / 629 m | **286 / 772 / 10,566 m** | **193 / 613 / 1,431 m** |

Per-latitude-band fits (one model per band, all lons) reach an 18–37 m median on the samples they
keep in the 36–38°N and 38–40°N bands, but they reject about 30% of samples, which is the vertical
seams showing through. The 32–36°N band stays at about 210 m.

**Exploratory per-sheet check: inconclusive, not a pass.** Each sheet was fitted only to its own
interior lines (2°×2° boxes between the measured seams), with leave-one-line-out. A sheet has one
interior meridian and one interior parallel plus a few teal lines, so its affine is
**under-determined**. Leave-one-line-out blows up to km (e.g. 36–38N × 37–39E: fit 20 m,
held-out 600–630 m; other sheets km). Whether the seam neatlines belong to this sheet or its
neighbour is not settled either. A per-sheet model is therefore not validated by this run.

## What is built (committed)

`raster-chart-viewer/src/raster_chart_viewer/chartfit_solve.py`, new section "Chart projection
model (U9, gate run 4)". It is pure Python with no pyproj, so the runtime and the test venv stay
Pillow-only:

- `lcc_forward`/`lcc_inverse` (WGS84 LCC, 1 standard parallel) and `tm_forward`/`tm_inverse`
  (Snyder series), with `wgs84_to_utm_north` (forced zone). In scratch these were checked against
  pyproj 3.8: LCC to < 1e-8 m; TM ≤ 1.3 mm within 3.5° of the central meridian, 0.1 m at 6.5°.
- `ProjectionModel` (px → affine → projected → lat/lon, and back). The one shape parameter is
  lat₁ for LCC (lon₀ is fixed, because rotation about the apex is absorbed by the affine) or lon₀
  for TM.
- `ChartControl` (kinds point / meridian / parallel / utm_easting / utm_northing; it rejects
  non-finite values), `control_residual_m` (ground metres), `initial_projection_model` (linear
  seed).
- `fit_projection_model`: Huber-weighted Gauss–Newton with a numeric Jacobian, Marquardt diagonal
  damping, the shape step clamped to ±1°, then iterative rejection beyond 4 robust sigmas. Rejected
  controls are reported by index and error.
- `holdout_by_group`: leave-one-group-out (group = a line or a region).

**Not yet built:**
- the synthetic tests (recover known LCC/TM parameters from noisy synthetic samples with outliers;
  pyproj cross-check under `importorskip`);
- a `tools/fit_chart.py projection-fit` command that reads a controls JSON and writes the report
  and SVG;
- porting the line-profile measurement out of scratch;
- the run-4 report and its SVG.

The existing suite still passes (61 tests in test_chartfit*.py). ruff format, ruff check and
`mypy --strict src` are clean.

## Navaid symbol inventory (from crops; no residuals computed)

- **Unambiguous VOR/DME symbol (a hexagon in a square):** ADANA (ADA), KARIATAIN (KTN), NATANIA
  (NAT), TANF (TAN, beside a "building" square), CHEKA (CAK).
- **Probable, needs a close crop:** DAMASCUS DAM (a square symbol next to the "DAMASCUS" box),
  KAHRAMANMARAS KHM (a circle symbol on the runway).
- **Circle with a leader line from a navaid box:** MUT ("VOR DME-NDB MUT"), LATAKIA LTK homer
  ("NDB LATAKIA"), LARNACA LCA homer ("NDB LARNACA LT"). The Larnaca circle sits about 70 px
  (≈2 km) west of the DCS position.
- **Only an airfield disc or a box leader to the disc, so excluded under U7:** TURAIF, GHI,
  GAZIANTEP, MARKA, KALDE, ALEPPO, Ercan, Famagusta, Incirlik, Akrotiri, BenGurion, Pafos, Prince
  Hussein, Ramat David, Rosh Pina, Tel Nof, Teyman, Hatzerim, HZR, Nevatim, Latakia VOR.
- **No symbol found near the DCS position:** BAYSUR, HATAY, CUKUROVA, SANLIURFA, ALANYA, KONYA
  (TACAN/VOR), DIYARBAKIR. DEIR EZ-ZOR has a "⊙" about 60 px NE of the position; it is ambiguous.
- The AIRPORT_HOMER (NDB) entries were not yet reviewed. Their crops are
  `crops/nav/homers_{a,b,c}.png`, and the wide Damascus crop shows an "NDB ABYAD" box.

At most about 10–12 candidates, so the ≥ 12-on-≥ 4-sheets bar is tight.

## Scratch (outside the repo; may vanish on reboot)

`/tmp/claude-1000/s/762382018130/scratchpad/chartfit4/`:

- venv: `python3 -m venv venv && venv/bin/pip install pillow pyproj numpy`.
- `chartio.py`: tile cache and crops from the installed zip, read-only.
- `model.py`, `fit.py`: numpy/pyproj model and robust fit.
- `linemeas.py`: the profile line localiser, with "black" and "teal" scores.
- `seed.py`: the seven by-eye crossings from `../chartfit/seed_points.json`, which are off by up
  to about 55 px.
- `survey.py`, `resurvey.py`, `teal_survey.py`: surveys.
- `holdout.py`, `tealcheck.py`, `bandfit.py`, `sheetcheck.py`, `jogs.py`, `partition.py`:
  analysis. The greedy seam partition is degenerate and should not be trusted.
- `navcrops.py`, `contact*.py`, `beacons_list.py`: the navaid crops and DCS navaids, the latter via
  world-model's `parse_beacons_lua` and `dcs_to_wgs84`.

**To regenerate**, from that folder:

1. `venv/bin/python survey.py 0` (seed model → `survey0.json`, `model1.json`; about 4 min).
2. `venv/bin/python cells.py survey0.json model1.json tmerc 39 model_tm39.json`.
3. `venv/bin/python bandfit.py survey0.json model_tm39.json`.
4. `venv/bin/python partition.py survey0.json model_tm39.json partition0.json`. This is needed only
   as the prediction source for step 5. Its leaf for 30–33N × 40–44E is degenerate, which is why
   survey1 has no data east of 40°E south of 33°N.
5. `venv/bin/python resurvey.py partition0.json 25 survey1.json`.
6. `venv/bin/python teal_survey.py 30 teal0.json`.
7. `venv/bin/python holdout.py survey1.json` and `venv/bin/python tealcheck.py teal0.json global_tmerc.json global_lcc.json`.

A prediction source better than step 4 would be the band models from step 3, as
`teal_survey.py` already uses.

## Next steps

1. **Take the finding to the user (main loop).** U9 as specified fails (held-out 286 m median at
   best, independent teal 193 m) because of separately placed paper sheets with seam jogs up to
   1.5 km. The options are:
   - (a) **per-sheet placement**: one shared projection shape plus an affine per paper sheet. This
     needs a sheet map (seams measured above), and each sheet needs more control than its interior
     lines: the **1′ minute ticks** along every graticule line (along-line constraints, about 60
     per degree) and the 10 km teal ticks, plus a rule for which sheet owns a seam neatline;
   - (b) **the click-calibration fallback**;
   - (c) accept a coarser bar.
2. If (a) is chosen: add minute-tick localisation, build the sheet map from the jog table and tint
   boundaries, fit per sheet, and validate by leave-one-line-out plus the teal lines. Then run the
   navaid gate on the candidates above, after reviewing the AIRPORT_HOMER crops.
3. Either way, finish the committed side: synthetic tests for `fit_projection_model` (recover
   LCC lat₁ and TM lon₀ from noisy samples with 5% outliers; the rejection count; a
   leave-one-group-out sanity check; a pyproj cross-check under `importorskip`), a
   `fit_chart.py projection-fit` command, and the run-4 report and SVG (residual pattern over the
   chart outline).
