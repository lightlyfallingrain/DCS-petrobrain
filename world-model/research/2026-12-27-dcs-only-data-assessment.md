# Could world-model run on DCS data alone?

<!-- doc-provenance:start -->
**Evidence for:** [[WM-B21]]
<!-- doc-provenance:end -->

2026-12-27. Desk assessment for a DCS World video game add-on (Petrobrain; nothing here controls real
hardware). The evidence is code on `main` plus earlier research. No new live measurement was made.
The decision it feeds is [[WM-B21]].

Question: world-model builds whole-theatre stores from SRTM elevation and Geofabrik OSM. What does
Petrobrain actually query from it, and could DCS supply that, either from its files or by incremental
live queries?

## Who queries world-model at runtime

```
body-layer ──in-process (PYTHONPATH)──► query/, store/   per contact, callout, mark, poll
mission-interpreter ──HTTP :7792──────► /describe_position, /find_place_by_name   mission load, nav-edit
brain-layer, aircraft-layer, radio, audio-adapter, wingbrain: no use
```

| Call site | world-model API | Data kinds | Player-facing use | Frequency |
|---|---|---|---|---|
| `body-layer/src/belief/enrichment.py:442` (`semantic_facts_for`, via the 50 m cache at `:713`) → `belief/tools.py` `describe_contact`, `mission_memory/admission.py` | `describe_position` | settlement, road, water, ridge/valley, landcover, coastline | Petrovich's landmark wording ("near X", "in a valley", "over the sea"); mission-memory landmark | per contact, on each cache miss; about 42–51 ms per call |
| `belief/tools.py` `describe_our_position`, `mission_memory/marks.py:85` | `describe_position` | same | "currently near X"; label on a spoken mark | per request / mark |
| `enrichment.py:633` → `perception/geometry.py` | `store.reader.sample_grid("elevation")` | elevation | ground position of a contact from bearing + range | per cache miss |
| `enrichment.py:799` | `divides_between`, `nearest_feature` ridge/valley | ridge/valley | "beyond the ridge", "next valley" | per contact-facts build |
| `belief/tools.py` (brain tool) | `find_place_by_name` | settlement, named_place, airfield, navaid | place name → position | per tool call |
| `perception/forest.py:165` | `containing_polygons` landcover + settlement | landcover, settlement | forest/town hides expected-area-check targets | per pending check per poll, cached per 50 m cell |
| `mission-interpreter/src/world_enrich/enrich.py`, `schema/briefing_facts.py`, `service/nav_edit.py` | HTTP `/describe_position`, `/find_place_by_name` | settlement, airfield, runway, towns, navaids | place names in briefing, nav table, nav-edit | mission load; per nav-edit row |

Built but not used at runtime: HTTP `/line_of_sight` and `/mgrs_to_position`; `query/line_of_sight.py`;
`perception/geometry.py` `elevation_at` (tests only); the probe store (`docs/M8_PROBE_STORE.md`); and the
`describe_position` fields elevation, surface_type, nearest_junction, navaids, mgrs.

The live terrain checks during flight already come from DCS, not world-model:
`aircraft-layer/dcs-export/petrobrain-line-of-sight-hook.lua` handles line of sight, `probe_points`,
`terrain_points` and mark heights at 1 Hz.

## Data kinds against DCS sources

| Data kind | Source now | From a DCS file | From a live DCS query |
|---|---|---|---|
| Settlement name + outline | OSM (`build/ingest_osm.py`) | `towns.lua`: name + point only, no outline (`2026-09-12-m9-tactical-landmarks-recon.md`) | `world.searchObjects(SCENERY)` buildings grouped into an outline: **never run, cost unknown** |
| Forest / landcover | OSM | trees are in `.surface5`, not decoded (X-B32) | **none**: `land.getIP` cannot see trees and `getSurfaceType` has no forest class (`aircraft-layer/research/2026-09-29-tree-los-probe-results.md`) |
| Water / coastline | OSM | — | `land.getSurfaceType` water / shallow water: extent only, no names |
| Ridge / valley | SRTM → geomorphons | per-node heights in `.surface5` not decoded; estimated 1–2 weeks (`2026-09-29-surface5-elevation-confirmed.md`) | `land.getHeight` grid; geomorphons needs a margin of several km around each tile (`docs/M8_PROBE_STORE.md`) |
| Elevation | SRTM (`build/ingest_srtm.py`); mean −7.19 m, σ 11.52 m against DCS ([[WM-M7]]) | as above | `land.getHeight`: exact, 2.3 µs per point warm, 9.2 µs first touch |
| Roads, junctions | DCS `.routes` (`build/ingest_roadnet.py`, [[WM-M10]]) | ✓ | — |
| Airfield / runway / navaid | DCS `beacons.lua` (`build/ingest_beacons.py`) | ✓ | `world.getAirbases()` (more complete; not read yet) |
| Peaks, dams, villages by name | `towns.lua` + OSM | partly | — |

## Constraints on live queries

- Bridge cost: fixed overhead 0.00 ms per call. A 2,601-point batch peaked at 24–26 ms and the
  stutter was felt. Working cap: about 215 `getHeight` points or 130 rays per 2 ms batch. Whether 2 ms is
  imperceptible has never been flown (`aircraft-layer/research/2026-10-05-elevation-cost-probe-results.md`,
  `2026-09-29-bridge-call-cost-at-scale.md`).
- `land.profile` returns a terrain line in one call: 14 points at about 77 m spacing in 1 ms.
- X-B26 (closed 2026-10-05): no live elevation polling, and `.surface5` is parked. The multi-resolution
  sampling design around the aircraft is not built (`plans/live-terrain-sampling/design-input.md`).

## Findings

- world-model's unique runtime contribution is mostly **OSM semantics**: settlement names and outlines,
  forest, water and coast. It also supplies **SRTM** ridges/valleys and contact ground height.
- DCS can supply elevation, roads, airfields and water extent.
- Ridges/valleys and settlement outlines may be possible live. Both are unmeasured.
- Forest and most names (water, peaks, OSM villages) have no DCS source we can reach today.
- body-layer's "near X" uses OSM settlements only. `towns.lua` names reach players only through
  `find_place_by_name`.

## Open questions

1. What does a `world.searchObjects(SCENERY)` sweep cost, and does grouping its buildings give usable
   settlement outlines?
2. Can a local height grid around the aircraft, built within the 2 ms batch cap, feed a ridge/valley
   classifier that needs a margin of several km?
3. Is a live mission available when mission-interpreter enriches, so that it could query DCS then?
4. Does the `.surface5` layout hold on theatres other than Syria?
