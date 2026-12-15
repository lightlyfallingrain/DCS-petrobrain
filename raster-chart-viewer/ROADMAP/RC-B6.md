# RC-B6 — Chart fit for Afghanistan (HQ chart layers)

- [~] **RC-B6 — Fit Afghanistan's chart pixels to DCS x/z, for [[RC-4]]'s HQ sheets.**
  #status/in-progress
  Filed 2026-12-10 from `plans/hq-chart-layers/plan.md`. It comes after [[RC-B5]], in the user's
  order (Syria, then Caucasus, Afghanistan, Kola).

  It uses the same tool and the same gate as Syria. Afghanistan's tmerc is `confirmed` against a
  live probe (`world-model/research/2026-10-05-afghanistan-projection-live-check.md`). That probe
  also lists 26 airbases, but airfield positions are **not** used for the gate (user U7,
  2026-12-10: *"ignore the airfield positions, since they are not relieable ... navaid position
  was (much more) reliable, use them"*): the check points are navaids from `beacons.lua`.

  **UTM zone boundaries (user, 2026-12-10, *"Have the alignment work take this into account"*).**
  MGRS 100 km squares are cut at every UTM zone edge (every 6° of longitude), and the two zones'
  grids meet at a few degrees' angle there. The fit must read each side's printed grid in its own
  zone (forced-zone UTM), never assume a 100 km square width or one grid direction across the
  edge, and keep at least one gate navaid away from it per zone. Zone edge(s) on this map: **66°E** (zones 41/42, through the
  middle of the map).

  **Wanted next (user, 2026-12-14):** *"Once this phase completes (merged), we do need the other
  terrains"*. Starts when [[RC-4]] is merged, in the order Caucasus, Afghanistan, Kola. The
  acceptance is Syria's final one, not the one first written here: accuracy on the chart's printed
  latitude/longitude lines, navaids as a coarse check only (U21), and a desk check by eye with no
  flight (U22, `plans/hq-chart-layers/plan.md`).

  **Started 2026-12-15 on `feature/rc-b6-afghanistan-fit`, light path, as [[RC-B5]].** Scope
  carried over from RC-B5 (user, 2026-12-15: *"fit only area that exists in DCS"*): the 32m
  picture prints about 22-40N (Afghanistan and Pakistan to the Arabian Sea); the DCS terrain is
  about 28.8-39N, 60.2-75.3E (`afghanistan-full`'s envelope less its 0.3 deg pad,
  `world-model/research/2026-10-05-afghanistan-theatre-build.md`), so the seed's area box is
  28-39N x 60-76E. The 66E UTM zone edge does not matter for the same reason as in RC-B5: the
  fit reads only the latitude/longitude lines.
