# WM-M13 — ridges and valleys from gathered heights

Petrobrain is a single-player DCS World video game add-on; nothing controls real hardware.
Roadmap: `world-model/ROADMAP/WM-M13.md`. Architecture: [WM-B21 plan](../wm-b21/plan.md). Evidence:
`world-model/research/2026-12-28-wm-b21-ridge-window-check.md`. Branch `feature/wm-m13`. Workflow:
non-agentic, self-review.

## Goal

"Beyond the ridge" / "in a valley" (body-layer `nearest_feature`, `divides_between`) answer from
ridge/valley lines derived from heights the gatherer stored (WM-M12), with no SRTM. Callers unchanged.

## Design

```
gatherer step ──stored leaf──► every 11.1 km cell whose window holds it → dirty (≈ 9 cells)
every pass (≥ 5 s apart, between requests): nearest dirty cell C, dropped from dirty
  ──► final in store meta? ─ yes ─► skip
  ──► window W = C ⊕ (2 km classify margin + 5 km trace pad), 100 m lattice, probe heights, gaps NaN
  ──► valid = points with heights over their whole 2 km neighbourhood; C not all valid → wait
  ──► geomorphons → close+thin → skeleton ∩ valid → trace over W
  ──► judge each whole line (length, relief) → cut to C
  ──► line touches a valid point next to a gap inside W → provisional
  ──► theatre store: replace C's rows; W gap-free → C final (meta key, LANDFORM_VERSION)
```

- Code: `gather/landform.py` (pure window processor), `gather/processing.py` (dirty cells, passes,
  theatre store), wired in `gather/runner.py`. Reuses `terrain.*` and
  `build.ingest_terrain.split_core_segments` unchanged; classifier knobs in cells at 100 m.
- **Judge whole, then cut**: recall 0.90 → 0.94 against the P0 reference; pad 5 km chosen
  (`world-model/research/2026-12-28-wm-m13-gathered-lines.md`). Lines crossing C's edge are stored
  per cell as touching rows, as at SRTM tile seams.
- **Rows**: kind ridge/valley, source "in-flight gather, derived", `source_ref` `<C>/<kind>_<n>`, tags
  `snail_cell`, `provisional`; provenance `dcs_derived`, confidence low.
- **Theatre store written in place**: derived from the probe store, so deleting it is safe: at start
  every cell holding gathered heights is dirty and refills. Departs from `open_for_build`'s "never
  patched in place". Short transactions; read-only readers wait under SQLite's 5 s busy timeout.
- Cost: ≈ 145 ms per pass, ≈ 3 ms per stored leaf.

## Decisions Requiring User Input

- **D1 — Answered (user, 2026-12-28): no SRTM stores.** Existing theatre databases moved aside;
  stores start empty. No SRTM-line handling; a store built with SRTM is not this milestone's case.
- **D2 — Answered (user, 2026-12-28): world-model creates the store.** When a mission starts on a
  theatre with no database, world-model creates it and inserts data incrementally; where a cell's
  ridge/valley lines change, they are overwritten.
  - Created store: schema plus the theatre's `<theatre>-full` region row from `build.region.REGIONS`
    (readers need it: theatre check, offset marks).
  - body-layer refuses commands when the store is missing at its own mission-start check, so the
    gatherer also ensures every registered theatre's store at its own start; a mission on a theatre
    whose store is missing then races only when the gatherer starts after the mission.

## Stages

| # | Stage | Status | Checks |
|---|---|---|---|
| S1 | window processor | done | judged whole then cut; gap → provisional; waits for context; empty cell |
| S2 | theatre store: create when missing, replace a cell's rows | done | created store opens read-only with region; replace scoped to source and prefix |
| S3 | gatherer wiring | done | heights → rows `nearest_feature` finds; provisional then final; start marks; marking reach; pass interval |
| S4 | evidence | done | research note above |

Verified by hand: `describe_position` on a created empty store and on a filled one. Full suites
pass; self-review in `review.md`. Next: user decision on integration without independent
review.

## Out of scope

Settlements, roads, airfields (WM-M14–M15); SRTM/build made optional in docs and setup (WM-M16).
