# RC-B7 — Chart fit for Kola (HQ chart layers)

- [>] **RC-B7 — Fit Kola's chart pixels to DCS x/z, for [[RC-4]]'s HQ sheets.**
  #status/deferred
  Filed 2026-12-10 from `plans/hq-chart-layers/plan.md`. It is last in the user's order.

  It uses the same tool and the same gate as Syria. Kola's tmerc is still `provisional`, so do the
  live `coord.LOtoLL` check first. Kola sits in the UTM Norway/Svalbard exception zones, so
  `dcs_coords`' forced-zone UTM is what lets the fit tool read its printed grid.
