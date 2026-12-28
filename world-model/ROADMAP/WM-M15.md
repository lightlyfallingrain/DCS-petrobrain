# WM-M15 — Roads, airfields and beacons from DCS without a theatre build

- [ ] **WM-M15 — roads gathered in flight; airfields and beacons from DCS at mission start.**
  #status/open · raised 2026-12-28 (user, [[WM-B21]])

  Why: today's road network comes from a 2.25 GB `.routes` file (Syria) parsed in the theatre build.

  Scope: roads by `land.getClosestPointOnRoads` from lattice points, chained into lines; if the P1 flight
  shows snapping too sparse, read `.routes` on Windows for the needed area instead. Airfields and
  runways from `world.getAirbases()` once per mission; beacons from `beacons.lua` via the collector.
  Design: `plans/wm-b21/plan.md`.

  Depends on: [[WM-M12]]; P1 probe results for road snapping and `getAirbases`.

  Next action: after [[WM-M14]]; P1 results in `world-model/research/2026-12-28-wm-b21-p1-gather-probe.md`.
