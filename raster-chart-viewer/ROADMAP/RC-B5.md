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
