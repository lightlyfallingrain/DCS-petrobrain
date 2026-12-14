# RC-B7 — Chart fit for Kola (HQ chart layers)

- [ ] **RC-B7 — Fit Kola's chart pixels to DCS x/z, for [[RC-4]]'s HQ sheets.**
  #status/open
  Filed 2026-12-10 from `plans/hq-chart-layers/plan.md`. It is last in the user's order.

  It uses the same tool and the same gate as Syria. Kola's tmerc is still `provisional`, so do the
  live `coord.LOtoLL` check first. *Corrected 2026-12-10:* Kola (about 64-72°N) is most likely
  **outside** the UTM Norway (56-64°N) and Svalbard (72-84°N) exception zones, so the ordinary
  6° zones apply; confirm against the chart's printed zone labels.

  **UTM zone boundaries (user, 2026-12-10, *"Have the alignment work take this into account"*).**
  MGRS 100 km squares are cut at every UTM zone edge (every 6° of longitude), and the two zones'
  grids meet at a few degrees' angle there. The fit must read each side's printed grid in its own
  zone (forced-zone UTM), never assume a 100 km square width or one grid direction across the
  edge, and keep at least one gate navaid away from it per zone. Zone edge(s) on this map: **24°E, 30°E and 36°E**
  (zones 34-37) -- the most of any map, so this terrain needs the per-zone handling most.

  **Wanted next (user, 2026-12-14):** *"Once this phase completes (merged), we do need the other
  terrains"*. Starts when [[RC-4]] is merged, in the order Caucasus, Afghanistan, Kola. The
  acceptance is Syria's final one, not the one first written here: accuracy on the chart's printed
  latitude/longitude lines, navaids as a coarse check only (U21), and a desk check by eye with no
  flight (U22, `plans/hq-chart-layers/plan.md`).
