# WM-M16 — theatre build and SRTM become optional

Petrobrain is a single-player DCS World video game add-on; nothing controls real hardware.
Roadmap: `world-model/ROADMAP/WM-M16.md`. Parent design: `plans/wm-b21/plan.md`.

## Goal

A fresh clone runs on gathered data alone. The default world model is an empty theatre store that
fills as the player flies. No SRTM, no `.routes`, no OSM download and no 80 min build.

## User decisions (2026-12-29)

- **U1 — Answered: full build deprecated.** `tools/build_world_model.py` stays runnable but is no
  longer a documented setup step.
- **U2 — Answered: OSM optional.** OSM remains an opt-in import for forest and extra names; the user
  would rather not need it.
- **U3 — Answered: no coexistence.** The user deletes the full-build stores; no deduplication between
  build rows and gathered rows (WM-M15 F3 closes as not applicable).
- **U4 — Answered: plan approved as written**, including removing `run-world-build.sh`; agentic
  workflow (Implementer → Reviewer → Performance & Security → DoD).
- **U5 — Answered: non-agentic workflow** (user, `/non-agentic-workflow`, 2026-12-29); supersedes
  U4's agentic workflow. Verdicts are self-review; integration without independent DoD needs the
  user's go-ahead.

## Scope

```
 default                                  optional
 fresh clone ─► gather (flight) ─► <theatre>-full.sqlite ◄─ import_osm.py
                 heights, terrain type,   (created empty      landcover (forest), water,
                 ridges, settlements,      when missing)      coastline, OSM named places
                 roads, airfields,                            never settlements
                 navaids, towns.lua names
```

1. **OSM import tool** `world-model/tools/import_osm.py <theatre> --osm-pbf <file>`.
   - `build_region` cannot run on OSM alone (it parses `towns.lua` and `beacons.lua`), so its
     `.osm.pbf` stage moves unchanged into `build.pipeline.ingest_osm_pbf`, which hands each
     classified batch to a callback. No temporary store.
   - The OSM cache is the theatre store's sibling, `<theatre>-full-osm-cache.sqlite`; a full
     build's cache copied there is reused.
   - Streams the OSM rows of kind `landcover`, `water`, `coastline`, `named_place` into
     `<theatre>-full.sqlite` (created by `ensure_theatre_store` when missing) under a new source
     row, so memory stays bounded (Kola's forests may be ~10⁶ rows); then deletes the previous
     import's rows and source in one transaction. A failed import deletes its own rows instead.
     Gathered rows are untouched. OSM `settlement` rows are dropped: gathered outlines own
     settlements. Re-running replaces, never duplicates.
2. **Gather keeps `towns.lua` names after an OSM import.** `gather.towns.has_named_places` asks for
   named places of the gather's own `towns.lua` source, not of any source; otherwise an OSM import
   before the first flight suppresses `towns.lua` names.
3. **Docs.** `world-model/RUN.md` rewritten around the default: setup, gather (current §4.1 moved up),
   query, optional OSM import (download/clip steps kept), full build in one short deprecated
   section. States what is lost without OSM: forest hides no area-check target
   (`plans/wm-m14/review.md` F5), no water/coastline, fewer names. Without the build: no road
   junctions (no consumer outside world-model), no elevation outside flown areas.
   `tools/describe_position.py` reads the probe store beside its store, so the documented query
   shows gathered heights (the API already did).
4. **Run script.** `run-scripts/run-world-build.sh` (full build) replaced by
   `run-scripts/run-world-osm-import.sh <terrain>`.

## Non-scope

- Removing the build code (deprecated, not deleted).
- Unregistered theatres, per-theatre beacon counts, projections, file refresh: WM-M17.
- Deduplicating build and gathered rows (U3).

## Verification

- Test: fresh empty store from `ensure_theatre_store` answers `describe_position` and
  `find_place_by_name` without error (elevation unavailable outside gathered area).
- Test: `import_osm` on a small synthetic `.osm.pbf` writes only the four kinds, keeps gathered rows,
  replaces on re-run.
- Test: `has_named_places` false with OSM names only, true after `store_towns`.
- world-model format, lint, mypy, full tests. No other subproject's code changes.
