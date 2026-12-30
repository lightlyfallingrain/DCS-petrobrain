# WM-M16 review (self-review)

Petrobrain is a single-player DCS World video game add-on; nothing controls real hardware.
Role: self-review (non-agentic workflow, U5), not an independent DoD. Branch `feature/wm-m16`
from `main` `e5423997`; verdict at the commit that adds this file.

## Verdict

Plan items 1–4 implemented; no correctness defect open. Integration without independent DoD needs
the user's go-ahead.

## Coverage

| Item | Where | Evidence |
|---|---|---|
| 1 OSM import | `gather/osm_import.py`, `tools/import_osm.py`; build's `.osm.pbf` stage now `build.pipeline.ingest_osm_pbf` | four kinds only, gathered rows kept, re-run replaces, failed run keeps previous, missing store created (`tests/test_osm_import.py`); build cache parity tests unchanged and passing |
| 2 `towns.lua` after OSM | `gather/towns.has_named_places` asks for its own source | `test_osm_names_do_not_stop_towns_lua_names` |
| 3 Docs | `world-model/RUN.md` rewritten; M9 doc pointer | fresh store answers `describe_position`/`find_place_by_name` (`test_a_fresh_store_answers_without_gathered_data`) |
| 4 Run script | `run-world-build.sh` → `run-world-osm-import.sh` | `bash -n`; CLI smoke on a scratch store |

## Findings

| # | Finding | Action |
|---|---|---|
| S1 | Keeping all rows in memory before writing risks Kola-scale forests. | Fixed: streams under a new source, deletes the previous import after success |
| S2 | During an import, readers see the previous import plus the new rows written so far (duplicate landcover/water). | Accept: import runs with gather stopped, off-flight |
| S3 | Import and gather both write the store; nothing enforces stopping gather. | Documented (RUN.md §5.2, troubleshooting) |
| S4 | `describe_position.py` ignored the probe store, so the documented query showed no gathered heights. | Fixed (plan item 3 note) |
| S5 | Gathered settlement naming reads only DCS-provenance names, so OSM names cannot rename outlines. | Verified, no change |
| S6 | A leftover full-build store would now gain `towns.lua` names twice. | Accepted by U3 (build stores deleted) |
| S7 | First import of a theatre without a copied cache classifies the whole file (minutes). | Documented |

## Risk surfaces (self-review)

- Security: local files only, path from CLI; SQL parameterised; no new dependency or network call.
- Performance: import memory bounded by one batch; build path unchanged.

## Checks

| Subproject | Result |
|---|---|
| world-model | format (check), lint, mypy pass; full suite 733 passed, 3 skipped |
