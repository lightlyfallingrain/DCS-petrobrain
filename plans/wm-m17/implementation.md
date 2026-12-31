# WM-M17 implementation

Petrobrain is a single-player DCS World video game add-on; nothing controls real hardware.

Budget exception (user approved): keeps the full review findings and test names, 2026-12-30.

- Role: implementer. Branch `feature/wm-m17`; revision is the commit holding this file.
- Status: findings of the review (`85c67207`) and re-reviews (`8c5b1069`, `766a91a4`) addressed;
  re-review requested.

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
| P3 name identity | Case: theatre names compare ignoring case wherever read: collector folder lookup, `dcs_coords` registry (`projection_for`, `known_good_projection`), store-region checks in body-layer and the API (`store.theatre.same_theatre`). No store is rewritten, so nothing depends on gather seeing the mission first. Other spelling: not resolved, see limits | `test_a_terrain_spelled_in_another_case_is_one_terrain` (fitted + registered), `test_maybe_switch_theatre_takes_a_store_spelling_its_terrain_in_another_case` (before gather), `test_theatre_names_match_ignoring_case`, API `ELSEWHERE` case, `test_dcs_files_route_lists_terrains_and_answers_unchanged_files` |
| R1 first-mission race (re-review) | Superseded rename removed; body-layer accepts the folder-spelled store at once | as P3 |
| R2 registered alias (re-review) | Registry lookup ignores case, so `syria` keeps Syria's known-good projection | `test_a_terrain_spelled_in_another_case_is_one_terrain[Syria-syria]` |
| R3 probe store case (re-review 2) | Probe identity compares the theatre ignoring case on write and read (`probe_store.schema.identity_matches`); chunk size and spacing stay exact | `test_an_existing_probe_store_serves_its_terrain_in_another_case` (fails without the fix), `test_open_probe_store_accepts_its_theatre_in_another_case`, `test_describe_position_probe_store_answers_for_its_theatre_in_another_case` |
| R4 API connection per case (re-review 2) | Cache keyed by the case-folded name, after the name check | `test_case_variants_of_a_theatre_share_one_connection` |
| R5 single-theatre API (re-review 2) | `_require_theatre` uses `same_theatre` | `test_describe_position_accepts_the_bound_theatre_in_another_case` |
| P4 same-second change | `ETag` = nanosecond mtime + size replaces whole-second `Last-Modified` | same aircraft-layer test (0.8 s apart within one second) |

## Deviations from plan

- Projection and file versions in the store's `meta` table, not a new table (D5 updated).
- aircraft-layer does not read the registry; it only lists terrains and versions files.
- OSM import clips to the store's region and needs the gathered store.

## Checks

- dcs-coords 80 passed (ruff, mypy clean). `--verify` PASS: world-model, aircraft-layer,
  body-layer, mission-interpreter.
- Full suites: world-model 751, body-layer 5299, mission-interpreter 624 passed; aircraft-layer
  2497 passed, 1 failure that also fails on `main` (`test_flight_control_one_law_gate`, 1e-12
  float drift; untouched here).

## Limits

- A mission theatre spelled other than its folder (not just case) gets no files, so no store:
  logged, body-layer refuses. Research shows `entry.lua` `id` equals the folder name on the
  terrains checked (`world-model/research/2026-10-05-kola-caucasus-theatre-recon.md`); resolving
  via `entry.lua` would need evidence of a terrain where they differ.
- A terrain without `positionGeo`, or not tmerc of the registered form, refuses the fit (logged).
- Gather must run before the first mission on a new terrain; collector needs `--dcs-install`.
