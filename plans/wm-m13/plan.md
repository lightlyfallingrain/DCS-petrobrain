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
gatherer step ──stored leaf──► mark depth-2 cells whose window holds the leaf dirty
                               │
every process pass (≤ 1 per 30 s, between requests)
  dirty cell C ──► window W = C ⊕ (2 km classify margin + 5 km trace pad), 100 m lattice
                   heights from probe store `elevation` grid; missing = NaN
               ──► valid = points whose whole 2 km neighbourhood has heights
               ──► C core not all valid? ─ yes ─► wait (stays dirty)
               ──► geomorphons → family mask ∩ valid → close+thin → trace (whole window)
               ──► components from whole lines → relief filter on whole line → clip to C core
               ──► line touches invalid area or W edge → provisional
               ──► base store: replace C's gathered rows; SRTM lines inside C per D1
               ──► W all valid → C final, never processed again
```

- **Reuse**: `terrain.geomorphons`, `terrain.skeleton`, `terrain.features` and
  `build.ingest_terrain._split_core_segments` unchanged; same knobs in cells (15-cell lookup,
  20-cell margin) at 100 m instead of 90 m. Core = lattice points `in_snail_cell_array` puts in C.
- **Filter before clip**: unlike the SRTM tile path, relief and length are judged on the whole traced
  line, then clipped to C. This removes the ~8 % edge loss P0 measured for cell-only tracing. Lines
  crossing C's edge are stored per cell as touching rows, same as SRTM tile seams.
- **Rows**: `kind` ridge/valley, one `source` row "in-flight gather (derived)", `source_ref`
  `<C>/<kind>_<n>`, tags add `snail_cell` and `provisional`; provenance `dcs_derived`, confidence low.
  Replacing C deletes rows with that source and `source_ref` prefix, then inserts.
- **Where it runs**: the gatherer process (`python -m gather`), which already owns probe writes and
  knows which leaf it just stored. One window is about 230 × 230 points (< 0.2 s, P0). Startup marks
  every depth-2 cell with covered leaves dirty unless its rows are final, so a base rebuild heals on
  the next session.
- **Base store written in place**: the reviewed architecture puts derived features in the base store;
  this departs from `store.writer.open_for_build`'s "never patched in place". Short write
  transactions on a fresh connection per pass; readers (`mode=ro`, rollback journal) wait out the
  lock under the default 5 s busy timeout.
- Window, pad, pass interval: bounded `GatherSettings` values.

## Decisions Requiring User Input

- **D1 — SRTM lines where gathered lines exist.** A base store built with SRTM already has ridge/valley
  lines. Inside a processed cell:
  - **A (recommended):** gathered lines replace SRTM: SRTM lines are cut at C's edge and the inside
    part dropped. DCS geometry is authoritative; no doubled ridges for `divides_between`.
  - B: gathered lines only when the store has no SRTM lines. Nothing changes on a store built with
    SRTM until WM-M16.
- **D2 — no base store.** The gatherer runs without one (WM-M12).
  - **A (recommended):** process nothing, log once. Creating a base store from gathered data is
    WM-M16 ("describe without a base store").
  - B: create a minimal base store now.

## Stages

| # | Stage | Checks |
|---|---|---|
| S1 | `terrain` window processor: heights array + core mask → features, filter-before-clip, provisional | unit: synthetic ridge across a cell edge kept whole-filtered; NaN frontier → provisional; equals tile path on a full window |
| S2 | base-store writer: replace cell rows; D1 cut of SRTM lines | unit: replace idempotent; SRTM cut leaves outside parts; reader sees rows |
| S3 | gatherer wiring: dirty cells, pass interval, final cells, startup reconcile, trace records | fake-collector loop test: covered area → rows appear, provisional then final; no base store per D2 |
| S4 | evidence: P0-style comparison of gathered pipeline vs SRTM tile path on DCS-like heights | measured agreement recorded in research note |

Full world-model suite at DoD; body-layer suite (reader seam unchanged).

## Out of scope

Settlements, roads, airfields (WM-M14–M15); base store from gathered data alone (WM-M16).
