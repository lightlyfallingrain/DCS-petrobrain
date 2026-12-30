# WM-M17 — a world model for any DCS terrain, refreshed when DCS files change

Petrobrain is a single-player DCS World video game add-on; nothing controls real hardware.
Roadmap: `world-model/ROADMAP/WM-M17.md`. Workflow: non-agentic (U3); verdicts are self-review.

## Goal

The crew works on any installed terrain module, registered or not. DCS's own files bound and
position what the world model holds; a changed `towns.lua`/`beacons.lua` is re-read at the next
mission start.

## Decisions Requiring User Input

- **U1 — Answered (2026-12-30): crew works anywhere.** Every projection consumer (world-model,
  body-layer, mission-interpreter) uses the fitted projection; not world-model alone.
- **U2 — Answered (2026-12-30): registered projections stay known-good.** Fit only unregistered
  terrains; tests fit the four registered ones and compare.
- **U3 — Answered (2026-12-30): non-agentic workflow.**
- **U4 — Answered (2026-12-30): plan approved as written**, including D1 and D3.
- **U5 — Answered (2026-12-30): live terrain Marianas** — "There may be Marianas. I can install it
  if it is not there yet." Live check at the end only if the user agrees then.

## Design

```
 collector (Windows, DCS install read-only)            world-model gather (startup + mission)
 GET /dcs_files/            ─► installed terrains ──► for each: ensure_theatre_store
 GET /dcs_files/<t>/beacons.lua ─┐                      registered? registry projection
 GET /dcs_files/<t>/towns.lua  ──┴► (If-Modified-Since)  else fit_projection(beacon pairs) ──┐
                                                         region = towns ∪ beacons + 30 km    │
                                                         store: region row + projection row ◄┘
 mission start: one conditional GET per file ─► 304: nothing │ 200: re-ingest, rename settlements

 consumers: dcs_coords.register_projection(theatre, params) from the store's projection row
   body-layer (in-process store read) · world-model API · gather · mission-interpreter (HTTP)
```

- **D1 — Fit source: `beacons.lua` `position`/`positionGeo` pairs** (no mission, no new Hook op;
  the Afghanistan method, 5 cm before rounding). `fit_projection` in `dcs_coords` (pure math):
  tmerc, `k_0=0.9996`, `lat_0=0` (all four theatres); for each integer central meridian near the
  pairs' mean longitude, false easting/northing are the mean offsets (closed form); take the best,
  round FE/FN to the metre when within 0.1 m. Refuse (fail loud, theatre stays unknown) unless at
  least 8 pairs and max residual ≤ 1 m. `positionGeo` positions nothing: it only fits the
  transform DCS itself uses.
- **D2 — Runtime registry in `dcs_coords`.** `THEATRE_PROJECTIONS` stays; add
  `register_projection(theatre, params)` and `has_projection(theatre)`. Lookups check the static
  registry first, so a registered theatre is never overridden. Still no I/O in `dcs_coords`.
- **D3 — Stores for every installed terrain at gather startup.** Replaces today's loop over
  `THEATRE_PROJECTIONS` (body-layer refuses the player at mission start when the store is
  missing). Collector `GET /dcs_files/` lists `Mods/terrains/<t>` directories that hold a
  `beacons.lua` (theatre name regex as today). A slow start at creation is accepted (user).
  A theatre first seen in a mission is created then too.
- **D4 — Region from DCS files.** `ensure_theatre_store` no longer reads `REGIONS`: the region is
  the union of `towns.lua` (projected) and `beacons.lua` points, padded 30 km per side
  (`derive_afghanistan_full_region.py`'s method). `towns.py`/`airfields.py` clip to the store's
  region row. `REGIONS` remains for the deprecated build and the OSM import.
- **D5 — Projection in the store's `meta` table** (key `projection`, JSON;
  `store.theatre`), written with the store; absent in registered theatres' stores. No DDL change,
  no `SCHEMA_VERSION` bump. Validation is shared: `dcs_coords.projections.params_from_mapping`.
- **D6 — No per-theatre counts.** `EXPECTED_TOWN_COUNT`/`EXPECTED_BEACON_COUNT` removed; the
  parsers stay strict per line and reject an empty table.
- **D7 — Refresh by HTTP conditional GET.** Collector answers `Last-Modified` and honours
  `If-Modified-Since` (one `stat` per file; `304` only for the same second). The store's `meta`
  records each file's `Last-Modified` (`dcs_file:<name>`). At each mission start (theatre session start in `Gatherer`), one request per
  file: `304` → nothing; `200` → replace that source's rows (`replace_features_by_ref_prefix`,
  existing) and re-name settlements (`mark_stored`). Navaids no longer skip when any navaid exists.
  Projection and region are not refitted.
- **D8 — Consumers.**
  - world-model API `TheatreRegistry.resolve` and body-layer's mission-start guard: theatre name
    regex before any path (security ordering kept), then store open, then register its
    projection row; missing row on an unregistered theatre → existing refusal path.
  - world-model API `GET /projection?theatre=<t>` (multi-theatre mode); mission-interpreter's
    `coords` fetches it once per theatre before converting (still in-process math; params are
    world data); a failed fetch retries after 60 s.
  - OSM import clips to the store's region (no `REGIONS`), so it works on any terrain; it needs
    the gathered store.
  - body-layer `_THEATRE_UTM_ZONES`/`_THEATRE_MGRS_BANDS` derived from the region row's corners
    through the projection; tests show equality with today's tables for the four theatres.

## Stages

1. `dcs_coords`: `fit_projection`, runtime registry. Tests: fit of each registered theatre's
   beacon pairs (fixture from parsed `beacons.lua` samples) reproduces registry values; refusal
   cases.
2. world-model: counts removed, `projection` table, region + projection at store creation,
   gather startup over installed terrains, conditional refresh, API resolve + `/projection`.
3. aircraft-layer collector: `GET /dcs_files/` listing, `Last-Modified`/`If-Modified-Since`.
4. body-layer guard + derived zones/bands; mission-interpreter registration.
5. Docs: RUN.md (any terrain), dcs-coords README, roadmap close-out.

## Non-scope

- Raster-chart-viewer calibration (user). A Hook `coord.LOtoLL` fit source (only if D1 fails on a
  real terrain). Refitting projection or region when files change. The deprecated build.

## Verification

- Per touched subproject (dcs-coords, world-model, aircraft-layer, body-layer, mission-interpreter):
  format, lint, mypy, full tests in own venv.
- Test: a store created for a theatre absent from the registry (fixture `beacons.lua`/`towns.lua`
  of a registered theatre under another name) yields the same conversions within 1 m.
- Test: unchanged file → `304`, no parse; changed file with a different entry count → stored.
- Live (only if agreed, U5): start a mission on an unregistered terrain; crew answers a position
  query.

## Risks

- A terrain's `beacons.lua` without `positionGeo`, or a non-tmerc projection: fit refuses loudly;
  fallback is the Hook fit (non-scope until seen).
- Terrain folder name ≠ mission theatre name (true for the four registered ones): the collector
  finds no files for the mission's theatre, so it stays unknown, logged — check on a live terrain.
