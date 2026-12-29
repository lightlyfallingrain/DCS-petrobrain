# WM-M17 — A world model for any DCS terrain, refreshed when DCS files change

- [ ] **WM-M17 — world-model gathers and stores any terrain module without a per-theatre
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

  Open question for design: the gather path also needs each theatre's projection
  (`dcs_coords.THEATRE_PROJECTIONS`). Snail cells and the lattice are UTM-based, and `towns.lua` holds
  only lat/lon. body-layer (9 modules), mission-interpreter and aircraft-layer read the same registry.
  The projection fits for Afghanistan came from `beacons.lua` position/positionGeo pairs, and DCS's own
  `coord.LOtoLL` can supply pairs in flight, so a fit without registration may be possible. Not yet
  checked.

  Depends on: WM-M15. Related: WM-M16.
