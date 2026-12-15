# RC-B6 — Chart fit for Afghanistan (HQ chart layers)

- [x] **RC-B6 — Fit Afghanistan's chart pixels to DCS x/z, for [[RC-4]]'s HQ sheets.**
  #status/done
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

  **Fit built, 2026-12-15** (fit `afghanistan-32m-rcb6`, DCS 2.9.32.30490; machine-local per
  U12). The seed needed its own starting meridian (`area.tm_lon0` 67): from Syria's 39.1 the
  survey's refit drifted to 46 and lost the lines. **169 cells, 143 `good`** after the user's
  clicks. The user's notes on the clicks: at 28N 71E a paper border runs ~2 km east of the
  meridian and the 28N line jumps ~1.5 km north at it; along 28N the crossings were clicked on
  the south sheet, where they are printed, since the north sheet does not show them; every seam
  toggle was accidental and was removed (*"reset all magenta line clicks"*). 21 cells miss the
  150 m bar on paper warp (worst points 140-400 m) and fit the printed lines in close-ups. **Five
  cells on the eastern edge have two readable sides only** -- (31..33, 74), (35, 75), (38, 75):
  the printed chart stops near 74.8E -- and are extrapolated, ~1.3 km off at 33.5N 74 10'E. The
  user kept them in (option *"2"*: drawn, flagged) rather than refusing marks there.

  **Navaid gate: the 12-navaid count waived by the user** (*"accept this fix, there's nothing we
  can do about the navaids"*). Afghanistan's beacons sit on airfields, where the printed symbol
  cannot be tapped precisely (user). Four taps on four sheets clear the distance bar: median
  558 m, max 1285 m (RN 92 m, SP 304 m, KBL 811 m, MT.NDB 1285 m). Two taps removed: Multan VOR
  (misclicks, user) and **PR NDB, printed ~3 km from its DCS position** (the tap is on the
  printed "NDB OKTYABRSKY" symbol near Dushanbe) -- ED's placement, as Sochi CO in [[RC-B5]].
  The fit was PUT by hand with those numbers, since `navaid-gate --report` refuses under 12.

  **Done 2026-12-15.** Desk check by the user on the fit-check sheet (197 crossings, 49 navaids):
  *"fit accepted"*. Merged from `feature/rc-b6-afghanistan-fit` as `ecd12e7e`.

  **Does this change what comes next?** Kola [[RC-B7]] stays next. Two things carry over: set the
  seed's `area.tm_lon0` to the middle of the terrain from the start (the survey's default is
  Syria's 39.1E, and Kola is near 21E), and expect a navaid gate short of 12 tappable navaids --
  the user's waiver here was for Afghanistan's airfield-sited beacons, so ask again for Kola.
