# WM-M17 implementation

Petrobrain is a single-player DCS World video game add-on; nothing controls real hardware.

- Role: implementer. Branch `feature/wm-m17`; revision is the commit holding this file.
- Status: review findings of `review.md` (independent review at `85c67207`) addressed; re-review
  requested.

## Coverage

| Decision | Where |
|---|---|
| U1 crew works anywhere | `dcs_coords.register_projection`; world-model gather/API/OSM import; body-layer `open_world_model` + mission-start guard; mission-interpreter `coords.ensure_projection` (fetches `/projection`, retries after 60 s) |
| U2 registered stay known-good | `register_projection` ignores registered theatres; fit only for absent ones (`gather.theatre_store`) |
| D1 fit | `dcs_coords/fit.py`: ≥8 pairs, ≤1 m, FE/FN rounded within 0.1 m |
| D3/D4 stores for installed terrains, region from files | `Gatherer._prepare_installed`, collector `GET /dcs_files/`, `derive_region` (towns ∪ beacons + 30 km) |
| D6 no counts | `dcs_data.towns`/`beacons`: any count, empty table refused |
| D7 refresh | collector `ETag`/`If-None-Match`; `Gatherer._ensure_towns`/`_ensure_beacons` once per mission sequence |
| D8 zones/bands | `mark_geometry.region_zones_and_bands`, equal to the old tables for all four theatres |

## Review findings

| # | Resolution | Test |
|---|---|---|
| P1 legacy rows | A refresh also deletes the deprecated build's `towns.lua` rows and `beacons.lua` navaids (`store.writer.delete_features_of_source`); its airfields and every other source stay | `test_a_refresh_replaces_the_full_builds_rows_and_keeps_others` |
| P2 refresh gated | Both file checks run on the mission transition before the ownship check, whatever `scenery`/`airfields` | `test_terrain_files_are_checked_without_ownship_or_their_gathering` |
| P3 name identity | Case: the collector matches the folder ignoring case; gather renames a store's region to the mission's spelling (`store.theatre.adopt_theatre_name`). Other spelling: not resolved, see limits | `test_the_mission_spelling_of_a_terrain_name_is_adopted`, `test_dcs_files_route_lists_terrains_and_answers_unchanged_files` |
| P4 same-second change | `ETag` = nanosecond mtime + size replaces whole-second `Last-Modified` | same aircraft-layer test (0.8 s apart within one second) |

## Deviations from plan

- Projection and file versions in the store's `meta` table, not a new table (D5 updated).
- aircraft-layer does not read the registry; it only lists terrains and versions files.
- OSM import clips to the store's region and needs the gathered store.

## Checks

- dcs-coords 79 passed (ruff, mypy clean). `--verify` PASS: world-model, aircraft-layer,
  body-layer, mission-interpreter.
- Full suites: world-model 745 passed; aircraft-layer 2497 passed, 1 failure that also fails on
  `main` (`test_flight_control_one_law_gate`, 1e-12 float drift; untouched here).

## Limits

- A mission theatre spelled other than its folder (not just case) gets no files, so no store:
  logged, body-layer refuses. Research shows `entry.lua` `id` equals the folder name on the
  terrains checked (`world-model/research/2026-10-05-kola-caucasus-theatre-recon.md`); resolving
  via `entry.lua` would need evidence of a terrain where they differ.
- A terrain without `positionGeo`, or not tmerc of the registered form, refuses the fit (logged).
- Gather must run before the first mission on a new terrain; collector needs `--dcs-install`.
