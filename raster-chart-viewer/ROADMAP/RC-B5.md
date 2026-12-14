# RC-B5 — Chart fit for Caucasus (HQ chart layers)

- [ ] **RC-B5 — Fit Caucasus's chart pixels to DCS x/z, so that [[RC-4]]'s HQ sheets can be
  drawn on that terrain.** #status/open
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
