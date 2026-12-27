# World model

Persistent broad geographic understanding of DCS theatres. DCS is authoritative; external GIS enriches rather than replaces it.

## Constraints
- Read `docs/CONVENTIONS.md` for data acquisition/provenance. DCS installation read-only; verify version-specific claims in research.
- Exact runtime terrain/visibility comes from DCS, not the world-model approximation.
- Use dcs_coords for shared projections. Keep source/confidence per field and test spatial calculations against independent geographic control points.
- Use existing SQLite/R*Tree stores. Base region store is rebuildable; live probe data and expensive classified OSM cache are separate persistent stores. Never delete or overwrite them as part of base rebuild. Publish caches atomically with source/version/bounds validation.
- DCS roads are authoritative; no parallel OSM road classification. Honour holes and distinguish unmapped landcover from confirmed open ground.
- Measure at full-theatre scale, not only sample extracts. Long build operations use shared `src/progress.py` (roughly >30 seconds).
- Keep stores/data local and gitignored. Read-only API; preserve theatre validation and existing body-layer query seam.

## Commands
From repository root:
- `.claude/scripts/subproject-checks.sh world-model --verify`
- `.claude/scripts/fast-tests.sh --full world-model`

## References
`README.md`, `RUN.md`, `WORKFLOW.md`, `docs/CONVENTIONS.md`, `docs/M8_PROBE_STORE.md`, `src/store/`, `src/probe_store/`, `src/osm_cache/`, `src/query/`, research and ROADMAP entries.
