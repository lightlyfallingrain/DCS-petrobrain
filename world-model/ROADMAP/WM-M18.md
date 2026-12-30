# WM-M18 — Road lines follow DCS's road network

- [>] **WM-M18 — gathered road points are linked only where DCS's road network connects them
  (`land.findPathOnRoads`).** Raised 2026-12-29 (user, WM-M15 review R3, option B). Deferred
  2026-12-30 (user): probably not needed.

  Deferred because the gathered data does not show the problem. In the Latakia box, links between two
  points on known roads stay within 50 m of a road (55 of 12,109 over 30 m), and in Jablah DCS's road
  network has no street grid to cut across. Evidence:
  [2026-12-30 research note](../research/2026-12-30-wm-m18-gathered-road-links.md). Reopen only if
  wider gathered data shows cross-block links: gather more area by flying, above all over towns where
  DCS carries a dense street network (Damascus area), and repeat the check there against a reference.

  Why: WM-M15 links snapped road points that lie within 150 m of each other. In towns, many roads lie
  that close, so links cut across blocks: in a simulated 120 m street grid, 195 links did not follow a
  road. Road direction is then unreliable, and a crew line such as "follow the road north" needs real
  road lines.

  Required behaviour (user, 2026-12-29):
  - Check each candidate link against DCS's road network and keep only links that follow a road.
  - Roads may fill in more slowly as the player flies; that is acceptable.
  - Keep the frame time per DCS call to a minimum.

  First step: a DCS probe. `land.findPathOnRoads` has not been called live yet. Measure its result
  shape, its cost per call, and whether a short path between two snapped points shows a direct
  road link.

  Depends on: WM-M15.
