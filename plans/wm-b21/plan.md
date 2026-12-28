# WM-B21 — gather world data from DCS where the player flies

Petrobrain is a single-player DCS World simulation add-on; nothing controls real hardware.
Goal and the user's gathering scheme: [explore](explore.md). Status: design draft, decisions U1–U5 open.

## Architecture

```
 DCS (Windows)                      aircraft layer (Windows)          world-model service (Mac)
 ┌───────────────────────┐  raw    ┌──────────────────────┐  HTTP   ┌──────────────────────────────┐
 │ LOS hook, one bridge  │ ──────► │ collector: forwards; │ ──────► │ ingest → raw layer per kind  │
 │ call per poll:        │         │ once per theatre     │         │ coverage per snail leaf cell │
 │ getHeight/SurfaceType │ ◄────── │ reads towns.lua,     │ ◄────── │ gather planner (snail order, │
 │ searchObjects(SCENERY)│  next   │ beacons.lua (r/o)    │  next   │ skips covered cells)         │
 │ getClosestPointOnRoads│  cells  └──────────────────────┘  cells  │ processors: grid, coast,     │
 │ getAirbases (once)    │                                          │ settlements, roads, ridges   │
 └───────────────────────┘                                          └──────────────┬───────────────┘
                                                                     same queries  ▼  as today
                                                          body-layer (in-process), mission-interpreter (HTTP)
```

- Lua returns raw values only. Its one decision is a hard cap per call: a capped scenery search
  answers "truncated", and world-model splits that cell one level deeper.
- Planner and coverage live in world-model, so "already have it" has one owner.
- Lattice points sit on a fixed DCS x/z grid (100 m). Each point belongs to the snail leaf cell it falls
  in, so cells neither overlap nor leave gaps, even though snail cells are slightly skewed in DCS x/z.
- Processing runs when inputs are complete: ridges/valleys for a depth-2 cell (11.1 km) once it and its
  1.8 km classifier margin are covered; settlement outlines once a building cluster's cells are all covered.

## Data kinds

| Kind | DCS source | world-model processing | Evidence |
|---|---|---|---|
| Elevation | `land.getHeight` on the lattice | height grid | exact; 1.3 µs/point warm, 9.2 µs cold peak |
| Terrain type, water, coast | `land.getSurfaceType` on the lattice | classes; coastline from water edge | cost unmeasured |
| Settlements | `world.searchObjects(SCENERY)` per leaf cell, capped | cluster buildings into outlines; name from nearest `towns.lua` place | 106 buildings in 600 m in ~1 ms; dense cost unmeasured |
| Roads | `land.getClosestPointOnRoads` from lattice points | chain snapped points into lines | exists; fit and cost unmeasured. Fallback: `.routes` read on Windows (2.25 GB on Syria) |
| Airfields, runways | `world.getAirbases()` once per mission | as today | not read yet |
| Names, beacons | no scripting API known: `towns.lua`, `beacons.lua` read once per theatre by the collector, DCS install read-only | as today | file ingest exists |
| Ridges, valleys | gathered heights | existing geomorphons pipeline | edge effect: check P0 |
| Forest | none: no call sees trees (11 flights) | OSM opt-in only (WM-B21 B) | `aircraft-layer/research/2026-09-29-tree-los-probe-results.md` |

## Gathering budget

- One call ≤ 2 ms, from measured peaks: about 215 `getHeight` points cold. Leaf depth follows from it:
  depth 4 (1.23 km) is about 150 lattice points, depth 5 (412 m) about 17. P1 measures the mix.
- A depth-1 cell (33.3 km) holds about 111,000 lattice points: about 9 min at one 215-point call per
  second. A Mi-24 at 250 km/h crosses it in about 8 min. Call size and rate are bounded tuning values;
  how often a 2 ms call can run unfelt has never been flown.

## Reuse, not rebuild

- `dcs-coords` `snail.py`: cell maths and digit order.
- LOS hook `terrain_points` op (32 points at 1 Hz today): extend, so gathering shares the one bridge call.
- M8 probe store: accumulating store, coverage record per kind, drift checks. Re-key coverage from 5 km
  chunks to snail cells.
- world-model HTTP service (`:7792`): add the ingest and next-cells endpoints.
- Query API (`describe_position`, `divides_between`, `find_place_by_name`): unchanged for callers.

## Stages

- **P0, offline, no flight.** Ridges/valleys from a depth-2 window plus margin against the whole-tile
  output on SRTM. Record edge disagreement by margin, and compute time.
- **P1, one probe flight, DCS alone.** A probe Hook (precedent: `petrobrain-elevation-cost-probe-hook.lua`)
  measures `getSurfaceType`, capped scenery search per cell in a village and a city, road snapping
  against the existing roadnet, `getAirbases` completeness, and felt stutter at 2 ms per call at 1 Hz
  and 4 Hz.
- **P2, architecture.** Interfaces, store schema, how ownship reaches the planner, the fate of the
  build pipeline. Then roadmap entries per kind.

## Supersedes

- User direction 2026-10-05, *"not poll elevation data in DCS"* ([[X-B26]], [[WM-B7]]). Rejected then
  for a felt stutter from 2,601-point calls; this design caps each call near 215. Needs U1.

## Decisions Requiring User Input

- **U1** — Supersede the 2026-10-05 "no live elevation polling" direction? Recommended: yes.
- **U2** — Gathering target: the player's depth-1 cell only, or also the neighbouring depth-1 cell
  ahead when the player is near its edge? Recommended: add the cell ahead.
- **U3** — Order among siblings: numeric wrap as proposed, or nearest-ahead first? Same recursion
  either way. Recommended: nearest-ahead first.
- **U4** — First briefing in an unflown area (offline `.miz`): only `towns.lua` names and airfields,
  no settlement outlines or ridges yet. Accept, or gather the mission's waypoint areas first at
  mission start? Recommended: accept now; waypoint areas first later.
- **U5** — Agree to the P1 probe flight (DCS alone, about 5 min, stutter judged by you)?
