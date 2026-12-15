# RC-B5 — Chart fit for Caucasus (HQ chart layers)

- [x] **RC-B5 — Fit Caucasus's chart pixels to DCS x/z, so that [[RC-4]]'s HQ sheets can be
  drawn on that terrain.** #status/done
  Filed 2026-12-10 from `plans/hq-chart-layers/plan.md`. The user set the order: *"start with
  Syria. When it works, then Caucasus, Afhganistan, Kola."* It follows [[RC-4]].

  The same tool and the same gate as Syria (`raster-chart-viewer/tools/fit_chart.py`, plan
  Stage 2), with a new `fits/caucasus-<tier>.json`. Things specific to Caucasus:
  - Its RasterCharts are a multi-scale pyramid of per-tile zips, not one zip
    (`raster-chart-viewer/research/2026-11-16-rastercharts-all-terrains-recon.md`). The tier
    is settled (user, 2026-12-14): *"Caucasus - do alignment for the 32m tier map, not the
    others"*.
  - Its tmerc parameters are still `provisional`, fitted from beacons and never live-checked
    (`dcs_coords.projections`). Do the live `coord.LOtoLL` check first, as was done for
    Afghanistan.

  **UTM zone boundaries (user, 2026-12-10, *"Have the alignment work take this into account"*).**
  MGRS 100 km squares are cut at every UTM zone edge (every 6° of longitude), and the two zones'
  grids meet at a few degrees' angle there. The fit must read each side's printed grid in its own
  zone (forced-zone UTM), never assume a 100 km square width or one grid direction across the
  edge, and keep at least one gate navaid away from it per zone. Zone edge(s) on this map: **42°E** (zones 37/38, around
  western Georgia); the map's extent is approximate, so confirm with the chart's own printed zone
  labels.

  **Wanted next (user, 2026-12-14):** *"Once this phase completes (merged), we do need the other
  terrains"*. Starts when [[RC-4]] is merged, in the order Caucasus, Afghanistan, Kola. The
  acceptance is Syria's final one, not the one first written here: accuracy on the chart's printed
  latitude/longitude lines, navaids as a coarse check only (U21), and a desk check by eye with no
  flight (U22, `plans/hq-chart-layers/plan.md`).

  **Started 2026-12-15 on `feature/rc-b5-caucasus-fit`, light path** (user: *"yes"* to the main
  loop building it, checking and committing, merge on their word). **Scope (user, 2026-12-15):
  *"fit only area that exists in DCS"*.** The Caucasus 32m picture prints about 26-50E, 37-48N
  (the whole Black Sea); the DCS terrain is about 40.8-45.7N, 36.1-46.4E
  (`world-model/research/2026-10-05-kola-caucasus-theatre-recon.md`), so the survey covers the
  cells of 40-46N x 36-47E only (66 cells). A mark outside them is refused as off-chart. The
  seed file's new optional `area` (`chartlines.parse_seed_area`) carries the box, so Syria's
  survey is unchanged.

  **The UTM zone-edge concern above no longer applies to this fit** (main loop, 2026-12-15): it
  was written while the fit still read the printed UTM grid; since U20 the fit reads only the
  latitude/longitude lines and minute ticks, one 1 degree cell at a time, so the 42E zone edge
  matters only if a fallback reads the grid again. **The live `coord.LOtoLL` check is not a
  prerequisite either:** the Caucasus parameters already reproduce all 164 beacons'
  `positionGeo` to 0.066 m, and that is DCS's own lat/lon, the same source the probe would read.
  It can be run in passing on the next mission.

  **Fit built and gated, 2026-12-15** (fit `caucasus-32m-rcb5`, DCS 2.9.32.30490; machine-local
  per U12, never committed). Survey of 40-46N x 36-47E from a 7-crossing seed read off the
  picture: **63 of 66 cells `good`**; the area is one continuous printed sheet except a seam
  along 43E. User, on the paper border at 40N 42-43E: *"there *is* a paper seam, but it is so
  well aligned that it matches"* -- so m43:40, p40:42 and p40:43 are set `not_seam` (fit across
  as one line); m43:45 is set `seam` (the 46N parallel steps ~10 px at 43E). Left `needs_click`
  but fitted: (44,45) and (45,43), 95% within 189 m / 161 m against the 150 m bar (paper warp
  inside the cell), and (44,36), whose corner read disagrees with a neighbour's next to two
  blue isogonic ticks. Close-ups of the fit's 10' crossings, which it never uses, land on the
  printed lines in every cell checked (44N 36E, 45.5N 43E, 44.5N 45.5E, 43.5N 41.5E).

  **Navaid gate (U21): PASS, median 450 m, max 1249 m, 12 navaids on 6 sheets.** One tap
  dropped with the user's agreement (*"yes"*): **Sochi NDB `CO` is printed ~3 km from its DCS
  position** (2994 m; the tap was on the printed "NDB SOCHI" symbol south of Adler, the DCS
  beacon is at the runway's west end) -- ED's chart placement, the same kind as Syria's AKR.
  Advisory, not a failure: sheet 1_4 has one navaid (NZ) at 1249 m.

  **Done 2026-12-15.** Desk check by the user on the fit-check sheet (84 crossings, 42 navaids):
  *"good fit"*. Merged from `feature/rc-b5-caucasus-fit` as `0aff5b0e`.

  **Does this change what comes next?** Not the order (Afghanistan [[RC-B6]], then Kola
  [[RC-B7]]), but it lowers their cost: the seed `area` box limits a survey to the terrain
  itself, and fit-check labels now stay inside a fit's border. Expect the same for Afghanistan
  and Kola -- a chart that prints more than the terrain, fitted for the terrain only.
