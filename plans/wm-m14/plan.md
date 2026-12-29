# WM-M14 — settlements from gathered buildings

Petrobrain is a single-player DCS World video game add-on; nothing controls real hardware.
Roadmap: `world-model/ROADMAP/WM-M14.md`. Architecture and U1–U6: [WM-B21 plan](../wm-b21/plan.md).
P1 evidence: `world-model/research/2026-12-28-wm-b21-p1-gather-probe.md`. Branch `feature/wm-m14`.
Workflow: non-agentic, self-review.

## Goal

"Near X" / "in X" (body-layer `nearest_settlement`, `inside_settlement`; `find_place_by_name`)
answer from settlement outlines built from DCS building positions the gatherer stored, named from
`towns.lua`, with no OSM and no theatre build. Callers unchanged.

## Design

```
gatherer step (alternates kinds while both have work)
  elevation leaf (as WM-M12)            scenery leaf, only once its heights are stored
                                          all water → mark void, no call
                                          box: the cell's DCS corners + 5 m,
                                          y = the cell's height span ± 20 m (D5)
  ──► Hook `scenery` op: searchObjects(SCENERY), handler stops at the cap (500)
  ──► "seq|theatre|truncated|types|x,z,t;..."   truncated → ask the 9 parts one depth deeper
                                                 (floor depth 6, 137 m: stored as capped)
  ──► keep objects inside the cell (in_snail_cell_array) → probe store `feature`
      kind `scenery_object`, Point, subtype = DCS type name (raw, all types)

settlement pass (≥ 30 s apart, when a scenery cell was stored)
  buildings = scenery_object rows whose type is a building (classifier, derived)
  ──► link buildings ≤ 150 m apart (cKDTree) → clusters ≥ 5 buildings
  ──► cluster complete? every leaf under its bbox + 150 m scenery-done ── no ─► tag provisional
  ──► outline: 25 m raster, disks r 75 m, close, fill holes, trace outer ring, simplify
  ──► name: towns.lua place inside the outline (nearest the building centroid), else
      nearest ≤ 500 m; one place names one outline
  ──► theatre store: replace all gathered-settlement rows (source + ref prefix)

towns.lua: collector `GET /dcs_files/<theatre>/towns.lua` (DCS install, read-only) → once per
theatre → `named_place` rows (existing `ingest_towns`) in the theatre store, so names answer
before any building is gathered (U4).
```

- **Reuse**: gather op shape, splice safety, answer datagram, theatre check (WM-M12); planner and
  `finished_by_parts` (applied at depth 5 then 4); probe `feature` table; `replace_features_by_ref_prefix`;
  `ingest_towns` + `parse_towns_lua`; `simplify_ring`, `ring_area_m2`.
- **Rows**: kind `settlement`, subtype `built_up`, tags `area_m2`, `building_count`,
  `landcover_class` `built_up` (as OSM built-up rows), provenance geometry `dcs_derived`, name `dcs`;
  confidence geometry medium; uncertainty 75 m. Body-layer's settlement occlusion reads them as is.
- **Cost bound**: P1 measured 5 ms for 438 objects kept (≈ 11 µs each), so the 500 cap bounds one
  call near 6 ms; 4 calls/s at 17 ms peaks were not felt. Cap, link distance, minimum count,
  disk radius, name reach are bounded tuning values.
- **Box (D5)**: a box holds the cell with little overlap, so neighbours' objects barely count
  towards the cap, and its height range is exact. A sphere sized from the lattice left cell corners
  unsearched (review F6).

## Decisions Requiring User Input

- **D1 — Answered (user, 2026-12-29): name words.** Building = DCS type name containing HOUSE,
  BUILDING, BLOCK, COMERCIAL/COMMERCIAL, INDUSTRIAL, WAREHOUSE. Unknown names are not buildings (no
  false town). Raw type names stay in the probe store; the trace lists the commonest unclassified
  names per pass so flights can extend the words.
- **D2 — Answered (user, 2026-12-29): provisional early.** A cluster touching an ungathered cell is
  stored now, tagged `provisional`; every pass replaces all gathered-settlement rows, so it grows,
  shrinks or gains a name as gathering completes.
- **D3 — Answered (user, 2026-12-29): towns.lua places are settlements before outlines.**
  `nearest_settlement` answers from the nearer of an outline and a DCS `towns.lua` place point; an
  outline wins a tie and always beats a place point inside it.
- **D4 — Answered (user, 2026-12-29): an outline is no occluder; buildings are.** body-layer's
  settlement-outline "cannot look" is removed; each area-check probe point is clear only when
  `land.isVisible` and the Hook's `SEGMENT` building search (proven on buildings,
  `aircraft-layer/research/2026-09-29-bridge-terrain-probe-results.md` Finding 16) both pass. A
  failed building search answers unknown. Forest stays an outline test (trees are not scenery).

- **D5 — Answered (user, 2026-12-29): search a box, not a sphere.** `world.VolumeType.BOX`
  (`min`/`max`) is unflown; the first gather flight shows whether it returns scenery (trace
  `scenery_answer` `objects`, status `failed`). If it does not, go back to a sphere sized from the
  cell's corners.

## Stages

| # | Stage | Status | Checks |
|---|---|---|---|
| S1 | aircraft-layer: Hook `scenery` op, receiver, `/command/scenery`, `/scenery/latest`, `/dcs_files/<theatre>/towns.lua`, run script `--dcs-install` | done | `%d` template, stubbed LuaJIT run, wire bounds, path confined to `Mods/terrains/<theatre>/map/towns.lua` |
| S2 | world-model: scenery ingest, runner kind alternation, split on truncation | done | cell membership, water skip, waits for heights, split then parts, floor stored capped |
| S3 | world-model: settlement processor + towns ingest | done | clusters, provisional while incomplete, outline holds its buildings, naming rules, rows replace |
| S4 | readers end to end | done | `describe_position` inside/near and `find_place_by_name` on a gathered settlement; full suites |
| S5 | D3 place points as nearest settlement; D4 building-aware probe points, outline occlusion removed | done | place point answers with no outline, outline beats its point; stubbed Hook run: open 1, building 0, terrain 0, failed search unknown (fails on the old Hook) |
| S6 | D5 box search: Hook op, wire, world-model `cell_box` (fixes F6) | done | box holds a dense sample of the cell; stubbed Hook run passes BOX min/max |

Self-review: [review.md](review.md). Unflown: the first gather flight's trace (`scenery_answer`
`bridge_call_ms`, `settlements` `unclassified`) measures call cost and type-name coverage.

## Out of scope

Roads, airfields, beacons (WM-M15); SRTM/build optional (WM-M16); villages as aggregates of
individual houses for detection (later terrain semantics).
