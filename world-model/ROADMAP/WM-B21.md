# WM-B21 — Decide: reduce external data for setup and new theatres — CLOSED

**Closed 2026-12-30 (user):** decision B delivered as WM-M12–WM-M16, all closed.

- [x] **WM-B21 — choose how far world-model moves off external SRTM/OSM data.** #status/done · raised
  2026-12-27 (user)

  Why: anyone who clones the public repo must download DEM tiles and Geofabrik extracts, then run a
  full-theatre build of about 80 min. Every new theatre repeats that work. Evidence and data-kind matrix:
  `world-model/research/2026-12-27-dcs-only-data-assessment.md`.

  | # | Option | Setup for whoever clones the repo | New theatre | Lost | Unknowns |
  |---|---|---|---|---|---|
  | A | Keep the data, script the setup: one command per theatre downloads, then builds | downloads + ~80 min build, no hand steps | registry entry + raster fit + download list | nothing | build time unchanged |
  | B | Hybrid, DCS first: elevation/ridges sampled live around the aircraft; water from `getSurfaceType`; settlements from `towns.lua` + live building groups; OSM optional, for forest and extra names | no downloads to run; OSM opt-in | ≈ none for the core | forest occlusion and OSM names unless opted in | building-scan cost; live ridge grid; DCS available at mission load |
  | C | DCS only (B without OSM) | none | none | forest occlusion, OSM names, water names | as B |
  | D | Finish decoding `.surface5` heights (maybe trees) for an offline DCS-native build | no external downloads, still a build | only if the format holds across theatres | none if trees decode | 1–2 weeks, uncertain; layout checked on Syria only |

  Decision (2026-12-27): B. Core use should require neither external downloads nor a full-theatre
  build. Keep OSM opt-in for forest coverage and extra names. Refined 2026-12-28 (user): no prebuilt
  store; gather from DCS during flight, by snail cell, where the player flies.

  Ridges/valleys from gathered heights: exact per cell with a 1.8 km margin, lines traced area-wide
  (`world-model/research/2026-12-28-wm-b21-ridge-window-check.md`).

  Architecture reviewed 2026-12-28 (user). Delivered as [[WM-M12]]–[[WM-M16]]; design in the
  [plan](../../plans/wm-b21/plan.md).

  P1 flown 2026-12-28: 4 calls/s not felt, gatherer retuned
  (`world-model/research/2026-12-28-wm-b21-p1-gather-probe.md`).
