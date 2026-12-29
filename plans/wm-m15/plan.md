# WM-M15 — roads, airfields and beacons from DCS without a theatre build

Petrobrain is a single-player DCS World video game add-on; nothing controls real hardware.
Roadmap: `world-model/ROADMAP/WM-M15.md`. Architecture and U1–U6: [WM-B21 plan](../wm-b21/plan.md).
P1 evidence: `world-model/research/2026-12-28-wm-b21-p1-gather-probe.md`. Branch `feature/wm-m15`.
Workflow: non-agentic, self-review.

## Goal

`nearest_road`, `nearest_airfield`, `nearest_runway` and `navaids_within_radius`
(`describe_position`; body-layer "near a road", mission-interpreter waypoint labels) answer from
data DCS gives in flight and from `beacons.lua` via the collector, with no `.routes` walk and no
theatre build. Callers unchanged.

## Evidence: snapping is enough (offline check, 2026-12-29)

P1's 144 snapped road points at Stamo (12 × 12 lattice, 100 m) against stored roads:

| Compared with | Snapped points within 50 m | Notes |
|---|---|---|
| `.routes` roads (syria-full backup) | 80 of 142 unique, median 2 m | the other 62 lie on no `.routes` road |
| `.routes` + OSM roads (latakia-20km) | 142 of 142, p90 9 m, max 26 m | the 62 lie on OSM roads |

DCS snapping sees roads the `.routes` decode lacks. 88 % of `.routes` road length and 49 % of OSM
road length in the square lie within 60 m of a snapped point. The `.routes` fallback is not needed.

## Design

```
gatherer step: elevation, scenery, roads take turns while each has work
  roads leaf, only once its heights are stored
    all water → mark void, no call
    lattice runs of the leaf (cell_runs, as elevation)
  ──► Hook `roads` op: land.getClosestPointOnRoads('roads', x, z) per point
  ──► "seq|theatre|x,z;..."  (empty token = failed point)
  ──► keep snapped points inside the asked cell, dedupe (1 m) → probe store `feature`
      kind `road_point`, Point; cell coverage key `road`

road pass (≥ 30 s apart, when a road cell was stored)
  road_points ──► links ≤ 150 m (cKDTree) ──► minimum spanning forest
  ──► split at nodes of degree ≠ 2 → LineStrings, simplify
  ──► a line touching an ungathered road leaf → tag provisional (as WM-M14 D2)
  ──► theatre store: replace all gathered road rows (source + ref prefix)

once per mission (gatherer theatre session, retried until answered)
  Hook `airbases` op: world.getAirbases() raw: name, category, x, z,
    runways (name, course, length, width, x, z)
  ──► category-0 bases → `airfield` Point (no runway: subtype `helipad`) + `runway`
      LineString rows, replace gathered rows

once per theatre (as towns.lua)
  collector GET /dcs_files/<theatre>/beacons.lua ──► parse_beacons_lua + ingest_beacons
  ──► `navaid` rows only (airfields/runways come from getAirbases, exact)
```

- **Reuse**: gather op shape, `%d` splice, gather slot, theatre check (WM-M12); `cell_runs`, planner,
  `finished_by_parts`; scenery's void check and kind alternation (WM-M14); probe `feature` table;
  `replace_features_by_ref_prefix`; `dcs_files` and the towns once-per-theatre pattern;
  `parse_beacons_text` (split from `parse_beacons_lua` as towns was); settlement processor's
  pass cadence and provisional tagging; `simplify_ring`'s line counterpart if present.
- **Road rows**: kind `road`, LineString, provenance geometry `dcs_derived`, confidence medium,
  uncertainty 50 m (half the lattice step), tags `point_count`, `orientation_deg` (first segment),
  `provisional`. `nearest_road` accepts `dcs` and `dcs_derived`; nearest wins.
- **Airfield rows**: kind `airfield`, Point at `getPoint`, name from DCS, provenance `dcs`,
  confidence high, uncertainty 0. **Runway rows**: centre ± length/2 along true heading, name =
  airfield name, subtype None, tags `orientation_deg`, `runway_name`, `length_m`, `width_m`.
  `RunwayInfo.orientation_deg` reads `orientation_deg`, falling back to `beacon_direction_deg`.
- **Runway heading**: true heading = −`course` (radians). P1: runway "27", `course` 1.504 rad →
  274° true, which fits 27 (270° magnetic) with Syria's ~4° east variation.
- **Lua stays raw**: every airbase category goes on the wire; world-model keeps theatre bases (D2).
  Lua caps the count (truncation flag), nothing else.
- **No junctions** from gathered roads: nothing outside world-model reads `nearest_junction`;
  it stays absent without a build.

## Decisions Requiring User Input

- **D1 — Answered (user, 2026-12-29): small calls.** Snapping costs about 50 µs a point (P1: 144
  points 7 ms), five times a height; a whole depth-4 leaf would be ~7 ms. Roads get their own
  `Throttle` with the existing 2 ms budget, so they ask leaf parts (~17 points, ~1 ms), 9 calls a
  leaf; roads fill in behind heights and buildings.
- **D2 — Answered (user, 2026-12-29): all theatre bases, helipads tagged.** P1: all 225 Syria
  airbases report desc category 0 (theatre-built); 80 have runways, 145 have none (built-in pads
  `HC01`, `HS12`…, a few named strips). Every category-0 base is stored; one without runways gets
  subtype `helipad`. `nearest_airfield` skips helipads; `find_place_by_name` finds them. Other
  categories (mission FARPs 1, ships 2: units, not world data) are dropped; unflown, so the trace
  counts bases per category.

## Stages

| # | Stage | Status | Checks |
|---|---|---|---|
| S1 | aircraft-layer: Hook `roads` and `airbases` ops in the gather slot, schemas, receiver, `/command/roads`, `/roads/latest`, `/command/airbases`, `/airbases/latest`, `beacons.lua` served | open | `%d` template, stubbed LuaJIT run, wire bounds, path confinement |
| S2 | world-model: road ingest, third gather kind, void skip, D1 call size | open | cell membership, waits for heights, dedupe, coverage |
| S3 | world-model: road processor | open | chains a straight and an L road, junction splits, provisional, rows replace |
| S4 | world-model: airbases and beacons ingest | open | category 0 only, helipads skipped by `nearest_airfield`, runway geometry and heading, navaids only, retry until answered |
| S5 | readers end to end, docs | open | `describe_position` road/airfield/runway/navaid from gathered rows; full suites |

## Out of scope

Railroads; junctions; `findPathOnRoads` (unflown); SRTM/build optional (WM-M16).
