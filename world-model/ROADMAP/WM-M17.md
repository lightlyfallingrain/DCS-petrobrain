# WM-M17 — A world model for any DCS terrain, refreshed when DCS files change — CLOSED

**Closed 2026-12-30.** Merged from `feature/wm-m17`, integrated by user direction after self-review
and three independent review rounds (non-agentic workflow, no independent DoD). Record:
`plans/wm-m17/implementation.md`; last verdict `plans/wm-m17/review.md`. Not live-tested on an
unregistered terrain.

- [x] **WM-M17 — world-model gathers and stores any terrain module without a per-theatre
  registration; DCS terrain files are re-read when they change.** Raised 2026-12-29 (user, WM-M15
  review R4).

  Why (user, 2026-12-29): the data now comes from DCS, with no syncing to outside providers, so a world
  model should be created for any terrain module, registered or not. DCS terrain borders already bound
  what DCS can answer. When DCS updates `beacons.lua`, `towns.lua` or similar files, use the updated
  file even if its entry count changed.

  Required behaviour (user):
  - No per-theatre counts (`EXPECTED_BEACON_COUNT`, `EXPECTED_TOWN_COUNT`) and no registered region
    rectangle in the gather path.
  - At mission start, compare each of the mission theatre's DCS files with the gathered data's copy;
    read and ingest only a newer file. Otherwise no read: one filesystem check per file per mission.
  - Raster-chart-viewer's per-theatre map calibration is separate and out of scope.

  Projection (user, 2026-12-29): the theatre fits its own projection, if possible. The gather path
  needs one (`dcs_coords.THEATRE_PROJECTIONS`): snail cells and the lattice are UTM-based, and
  `towns.lua` holds only lat/lon. Fit it once, when the theatre store is created; a slow start on that
  occasion is acceptable. Sources of position/lat-lon pairs: `beacons.lua` position/positionGeo (the
  Afghanistan fit's source) or DCS's own `coord.LOtoLL` in the mission. Feasibility not yet checked.
  body-layer (9 modules), mission-interpreter and aircraft-layer read the same registry.

  Depends on: WM-M15. Related: WM-M16.
