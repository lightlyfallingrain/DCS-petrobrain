# WM-M17 review — self-review (non-agentic, U3)

Petrobrain is a single-player DCS World video game add-on; nothing controls real hardware.

- **Role:** self-review (implementer = reviewer; no independent DoD).
- **Revision:** `feature/wm-m17` (see the commit holding this file).
- **Verdict:** ready for the user's live check and merge decision.

## Coverage

| Decision | Where |
|---|---|
| U1 crew works anywhere | `dcs_coords.register_projection`; world-model gather/API/OSM import, body-layer `open_world_model` + mission-start guard, mission-interpreter `coords.ensure_projection` |
| U2 registered stay known-good | `register_projection` ignores registered theatres; fit only when absent (`gather.theatre_store`) |
| D1 fit | `dcs_coords/fit.py`; ≥8 pairs, ≤1 m, FE/FN rounded within 0.1 m |
| D3 stores for installed terrains | `Gatherer._prepare_installed`, collector `GET /dcs_files/` |
| D4 region from files | `gather.theatre_store.derive_region`; towns/navaids clip to the store's region |
| D6 no counts | `dcs_data.towns`/`beacons`: empty table refused, any count read |
| D7 refresh | collector `Last-Modified`/`304`; `Gatherer._fetch_changed` per mission sequence |
| D8 derived zones/bands | `mark_geometry.region_zones_and_bands`, equal to the old tables for all four theatres |

## Evidence

- Checks at this revision, each in its own venv: dcs-coords (ruff, mypy, 79 tests),
  world-model `--verify` PASS, aircraft-layer `--verify` PASS, body-layer `--verify` PASS,
  mission-interpreter `--verify` PASS. Full suites: world-model 742, body-layer 5298,
  mission-interpreter 624, aircraft-layer 2497 passed + 1 failure that fails on `main` too
  (`test_flight_control_one_law_gate`, a 1e-12 float drift; not touched here).
- Fit tests reproduce all four registered projections and pydcs's Marianas (rounded) from
  synthetic DCS-precision pairs; a 50 m bad pair, 7 pairs, out-of-range lat refuse.
- An unregistered theatre with Syria's geometry: store fitted, conversions within 1 m of Syria,
  gather gathers on it, API serves it, body-layer switches to it, mission-interpreter converts.
- Refresh: unchanged → asked once, `304`, nothing stored; v2 with another count → stored.

## Risk surfaces

- **Security:** every theatre string from DCS or HTTP passes `[A-Za-z0-9_]{1,64}` before any
  path or sqlite URI (gather, API, body-layer, collector, `create_theatre_store`). The listing
  reads directory names only, regex-filtered, capped at 256. `If-Modified-Since` is compared as a
  string, never parsed. Stored and fetched projections are validated (finite, in range).
- **Performance:** fits run once per new terrain (31 meridians, ~100 pairs). Mission start adds
  two conditional GETs. Zone/band derivation walks region edges once per region (cached).
- **Known limits:** the fit refuses a terrain without `positionGeo` or not tmerc of this form
  (logged; Hook `coord.LOtoLL` fit is non-scope). Body-layer refuses the player when gather has
  not made the store yet (gather must run before the first mission on a new terrain). Collector
  without `--dcs-install`: no stores (RUN.md says so).

## Next

- User: optional live check on Marianas (U5), then merge decision (no independent DoD).
