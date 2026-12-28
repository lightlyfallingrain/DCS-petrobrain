# WM-B21 — gather world data from DCS where the player flies

Petrobrain is a single-player DCS World simulation add-on; nothing controls real hardware.
Goal and the user's gathering scheme: [explore](explore.md). Status: design; decisions answered; P0 done; P1 written, not flown.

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
- Processing runs when inputs are complete. Ridge/valley classes and skeleton of a depth-2 cell (11.1 km)
  are exact once it and a 2 km margin are covered (P0). Lines are traced over the whole covered area and
  re-traced as it grows; lines reaching its frontier are provisional. Settlement outlines once a
  building cluster's cells are all covered.

## Data kinds

| Kind | DCS source | world-model processing | Evidence |
|---|---|---|---|
| Elevation | `land.getHeight` on the lattice | height grid | exact; 1.3 µs/point warm, 9.2 µs cold peak |
| Terrain type, water, coast | `land.getSurfaceType` on the lattice | classes; coastline from water edge | cost unmeasured |
| Settlements | `world.searchObjects(SCENERY)` per leaf cell, capped | cluster buildings into outlines; name from nearest `towns.lua` place | 106 buildings in 600 m in ~1 ms; dense cost unmeasured |
| Roads | `land.getClosestPointOnRoads` from lattice points | chain snapped points into lines | exists; fit and cost unmeasured. Fallback: `.routes` read on Windows (2.25 GB on Syria) |
| Airfields, runways | `world.getAirbases()` once per mission | as today | not read yet |
| Names, beacons | no scripting API known: `towns.lua`, `beacons.lua` read once per theatre by the collector, DCS install read-only | as today | file ingest exists |
| Ridges, valleys | gathered heights | existing geomorphons pipeline; per-cell skeleton, area-wide tracing | P0: exact with 1.8 km margin at 90 m |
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

- **P0, offline — done.** Classes and skeleton match the whole-tile output from a 1.8 km margin;
  traced lines differ by about 8 % unless traced over the wider area; under 0.1 s per cell; ready
  about 1.7 min after gathering starts. Evidence:
  `world-model/research/2026-12-28-wm-b21-ridge-window-check.md`.
- **P1, one probe flight, DCS alone.** A probe Hook (precedent: `petrobrain-elevation-cost-probe-hook.lua`)
  measures `getSurfaceType`, capped scenery search per cell in a village and a city, road snapping
  against the existing roadnet, `getAirbases` completeness, and felt stutter at 2 ms per call at 1 Hz
  and 4 Hz. Written: `aircraft-layer/dcs-export/petrobrain-wm-b21-gather-probe-hook.lua`, card
  `docs/acceptance/2026-12-28-wm-b21-gather-probe.md`; checked in a stubbed LuaJIT run only.
- **P2, architecture.** Interfaces, store schema, how ownship reaches the planner, the fate of the
  build pipeline. Then roadmap entries per kind.

## Supersedes

- User direction 2026-10-05, *"not poll elevation data in DCS"* ([[X-B26]], [[WM-B7]]). Rejected then
  for a felt stutter from 2,601-point calls; this design caps each call near 215 (U1).

## Decisions Requiring User Input

All answered 2026-12-28.

- **U1 — Answered: yes.** Live capped polling replaces the 2026-10-05 "no live elevation polling" direction.
- **U2/U3 — Answered: cell ahead, nearest first.** The user's recursion, with siblings ordered
  nearest-ahead first, and the neighbouring depth-1 cell ahead started when the player nears its edge.
- **U4 — Answered: accept.** First briefing over an unflown area has `towns.lua` names and airfields
  only. Waypoint areas first is a later option.
- **U5 — Answered: write the probe now, fly later.** Design proceeds without P1 data; P1 values stay
  marked unmeasured until flown.
