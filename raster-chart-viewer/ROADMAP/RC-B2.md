# RC-B2 — Drawing and measuring tools on the 64m tier

- [>] **RC-B2 — Extend the [[RC-2]] drawing and [[RC-3]] measuring tools to the 64m tier.**
  #status/deferred
  Filed 2026-12-08 by user direction: *"Support for 32km map \*only\* first, 64km later. Others not
  in scope."* Deferred until RC-2 and RC-3 are done on 32m.

  The 64m tier is a different chart series: an ONC-style chart, where 32m is TPC-style. It has its
  own pixel scale, and if the prefix means metres per pixel it is half the 32m resolution. So its
  distance scale needs its own check against its printed grid, as RC-3 does for 32m. Drawings are
  anchored to one tier's pixels. Whether a drawing made on 32m should appear on 64m needs a mapping
  between the tiers that does not exist yet. The two cover the same ground only "by eye"
  (`raster-chart-viewer/research/2026-11-16-rastercharts-all-terrains-recon.md`).
