# RC-B5 — Chart fit for Caucasus (HQ chart layers)

- [>] **RC-B5 — Fit Caucasus's chart pixels to DCS x/z, so that [[RC-4]]'s HQ sheets can be
  drawn on that terrain.** #status/deferred
  Filed 2026-12-10 from `plans/hq-chart-layers/plan.md`. The user set the order: *"start with
  Syria. When it works, then Caucasus, Afhganistan, Kola."* Deferred until Syria's fit has passed
  its flight check.

  The same tool and the same gate as Syria (`raster-chart-viewer/tools/fit_chart.py`, plan
  Stage 2), with a new `fits/caucasus-<tier>.json`. Things specific to Caucasus:
  - Its RasterCharts are a multi-scale pyramid of per-tile zips, not one zip
    (`raster-chart-viewer/research/2026-11-16-rastercharts-all-terrains-recon.md`). Which tier
    the viewer draws on there has to be settled first.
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
