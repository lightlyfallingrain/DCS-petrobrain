# RC-B7 — Chart fit for Kola (HQ chart layers)

- [x] **RC-B7 — Fit Kola's chart pixels to DCS x/z, for [[RC-4]]'s HQ sheets.**
  #status/done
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

  **Started 2026-12-15 on `feature/rc-b7-kola-fit`, light path, as [[RC-B5]]/[[RC-B6]]** (user:
  *"Map too, Kola terrain fit"*). As in RC-B5, the UTM zone edges above do not matter (the fit
  reads only the latitude/longitude lines), and the live `coord.LOtoLL` check is not a
  prerequisite: Kola's tmerc agrees with pydcs's and with a fit to all 69 beacons
  (`world-model/research/2026-10-05-kola-caucasus-theatre-recon.md`); run it in passing on a
  Kola mission. Seed: 8 crossings read off the picture, all within ~30 px of a TM-21E affine
  (21E runs straight up the picture); area 64-72N x 11-40E, `towns.lua`'s envelope (64.7-71.1N,
  11.7-39.5E) rounded out; `tm_lon0` 21.

  **Kola prints its graticule wider.** The first survey read only 61 of 191 cells: the survey
  took no line wider than 8 px (Syria's are 2-4 px), and Kola's measure 9 px median, 12 px at the
  90th percentile, so ~70% of samples were dropped. The seed's `area` now takes
  `max_line_width_px` (default 8, every other terrain unchanged; Kola 14), and a wide line's
  centre is no longer read 1.5 px off (the centroid window now reaches both half-height edges).
  Survey after the change: 4991 accepted samples (was 1595); **inside the DCS terrain 161 cells
  `good`, 36 to click**, mostly one corner not read. 24 more to-click cells lie outside the
  terrain (64N row west of 30E, five at 71N in the far north-east) and need no click.
  Paper sheets: two, split at 36E.

  **Fit built, 2026-12-15** (fit `kola-32m-rcb7`, DCS 2.9.32.30490, committed in
  `raster-chart-viewer/fits/`). 250 cell pieces, 174 `good`, none skipped. The user's corner
  clicks did not flip the remaining cells: their failing corners sit on clutter (a road junction,
  the Finland-Sweden border river), and the cells are fitted from their four sides anyway
  (median 10-15 m), so `build-fit` takes them, flagged. The user's notes: 71N 36E is placed
  correctly but could not be clicked (the magenta seam line took the clicks; the m36:70/71 toggles
  set `seam`, which the survey had already found); the 72N dots are correct; there is no chart
  south of 64N west of 33E (the strip below the picture cut). Close-ups of the fit on the
  picture at 66.5N 22E, 68.5N 30E (the worst cells, max 415 m), 70.5N 25E, 67.5N 36E, 65.5N 13E
  and 69.5N 33E: on the printed line, and on the 30' tick where printed, within 1-2 px.

  **Navaid gate: the 12-navaid count waived by the user** (*"waive the navaid check. They are
  mostly on airfields and the Kola terrain in DCS does not have all the real navaids. Use the
  reached alignment."*). 3 of 19 rings tapped, on 2 sheets: BNA 243 m, OP 431 m, NAT 1347 m
  (median 431 m, max 1347 m). PUT by hand with those numbers, as [[RC-B6]].

  **Done 2026-12-16.** Desk check by the user on the fit-check sheets (270 crossings, 19 navaids,
  two sheets over the 500-mark cap): *"fit accepted"*. Merged from `feature/rc-b7-kola-fit` as `3dece23a`.

  **Does this change what comes next?** It ends the user's terrain order (Syria, Caucasus,
  Afghanistan, Kola); Mariana Islands was never in it. One thing carries over to any later fit:
  check the picture's line width first (`area.max_line_width_px`), since a chart printed wider
  than Syria's fails quietly as "fewer than 3 sides" rather than as a width error.
