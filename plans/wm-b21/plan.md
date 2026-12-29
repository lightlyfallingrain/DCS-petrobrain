# WM-B21 — gather world data from DCS where the player flies

Petrobrain is a single-player DCS World simulation add-on; nothing controls real hardware.
Goal and the user's gathering scheme: [explore](explore.md). Status: P0, P1, P2 done; WM-M12 to WM-M14 merged.

## Architecture

```
 DCS (Windows)                 aircraft layer (Windows)             world-model service (Mac)
 ┌──────────────────────┐ UDP ┌─────────────────────────────┐ HTTP ┌──────────────────────────────────┐
 │ LOS hook, new op     │◄────│ POST /command/gather        │◄─────│ planner: theatre + ownship from  │
 │ `gather`: one cell,  │     │   {seq, kind, cell}         │      │  /mission_start, /telemetry;     │
 │ one bridge call per  │────►│ GET /gather/latest?seq      │─────►│  next uncovered cell, snail order│
 │ tick at its own rate │ UDP │ GET /dcs_files/<theatre>/   │      │ ingest → probe store (raw,       │
 │ raw values only      │     │  towns.lua, beacons.lua r/o │      │  precious; coverage per cell)    │
 └──────────────────────┘     └─────────────────────────────┘      │ processors → base store          │
                                                                    │  (derived, rebuildable)          │
                                                                    └────────────────┬─────────────────┘
                                                                     same queries    ▼  as today
                                                          body-layer (in-process), mission-interpreter (HTTP)
```

- world-model drives gathering as a client of the collector, the way body-layer already is. body-layer
  stays out of the loop.
- A cell request is a few integers (origin, counts, step, kind); Lua enumerates the lattice and returns
  raw values. Fixed-shape `%d` template splice, same safety argument as the existing ops.
- `gather` is a sibling op on the LOS hook's existing listener. It does not reuse `terrain_points`:
  that op is body-layer's terrain-ahead grid for the flight law. `gather` runs on its own cadence
  (rate and size are bounded tuning values), separate from the 1 Hz LOS call.
- The existing two-store contract carries over: the probe store holds what only a flight can produce
  and is never deleted; the base store is derived from it and rebuildable at any time.
- Lua's one decision is a hard cap per call: a capped scenery search answers "truncated", and
  world-model splits that cell one level deeper (P1 checks whether a handler returning false stops
  the search).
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
| Roads | `land.getClosestPointOnRoads` from lattice points | chain snapped points into lines | on DCS roads, incl. roads `.routes` lacks; ~50 µs a point (P1) |
| Airfields, runways | `world.getAirbases()` once per mission | airfield points, runway lines | 225 bases on Syria in one 9 ms call (P1) |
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
- LOS hook listener, template splice and answer delimiter: a `gather` op beside `probe_points` and
  `terrain_points`.
- M8 probe store: accumulating grids at 100 m, features, coverage, drift checks. Coverage gains a
  per-snail-cell key beside the 5 km chunks.
- `describe_position` already prefers probe-store elevation and surface type. Processors write
  features to the base store, so `describe_position`, `divides_between` and `find_place_by_name` are
  unchanged for callers.
- Existing ingest code for `towns.lua` and `beacons.lua`; the geomorphons pipeline for ridges/valleys.

## Milestones (thin chain first)

1. **Elevation and surface type, end to end**: hook op, collector relay, planner, ingest, cell
   coverage, `describe_position` answering from gathered data. Ends at body-layer's existing query.
2. Ridges/valleys from gathered heights (per-cell skeleton, area-wide tracing).
3. Settlements: building positions per cell → outlines; names from `towns.lua` via the collector.
4. Roads (snapping, or `.routes` read on Windows if P1 shows snapping too sparse); airfields from
   `getAirbases`.
5. SRTM and the full-theatre build become optional; OSM stays opt-in for forest and extra names.

Roadmap: [[WM-M12]]–[[WM-M16]], one per milestone above.

## Stages

- **P0, offline — done.** Classes and skeleton match the whole-tile output from a 1.8 km margin;
  traced lines differ by about 8 % unless traced over the wider area; under 0.1 s per cell; ready
  about 1.7 min after gathering starts. Evidence:
  `world-model/research/2026-12-28-wm-b21-ridge-window-check.md`.
- **P1, one probe flight, DCS alone.** A probe Hook (precedent: `petrobrain-elevation-cost-probe-hook.lua`)
  measures `getSurfaceType`, capped scenery search per cell in a village and a city, road snapping
  against the existing roadnet, `getAirbases` completeness, and felt stutter at 2 ms per call at 1 Hz
  and 4 Hz. Written: `aircraft-layer/dcs-export/petrobrain-wm-b21-gather-probe-hook.lua`, card
  `docs/acceptance/2026-12-28-wm-b21-gather-probe.md`. **Flown 2026-12-28:** 4 calls/s not felt;
  results `world-model/research/2026-12-28-wm-b21-p1-gather-probe.md`.
- **P2, architecture — reviewed 2026-12-28 (user).** Milestones minted as [[WM-M12]]–[[WM-M16]].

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
- **U6 — Answered (user, 2026-12-28): ahead first; stale cells drop.** When the aircraft outruns
  gathering, cells ahead keep priority. Queued cells left behind drop out ungathered and are queued
  again the next time the player is near them. The store grows only where the player flies. A covered
  cell is never polled again: once an area is in, gathering there costs no frames.
