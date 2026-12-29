# WM-M14 review — self-review

Petrobrain is a single-player DCS World video game add-on; nothing controls real hardware.

- **Role / workflow:** self-review (non-agentic workflow); not an independent review or DoD.
- **Revision:** S6 commit (box search, D5) on top of `4dd66fa4`.
- **Verdict:** ready to integrate, pending the user's call on integrating without independent
  review. BOX is unflown; the first gather flight decides it (F7).

## Evidence

- world-model: 709 passed, 3 skipped. aircraft-layer: 2445 passed, 1 failed (F4), stubbed LuaJIT
  Hook run included. body-layer: 5218 passed, 4 xfailed (at `4dd66fa4`; S6 does not touch it).
  ruff, format, mypy clean in all three.
- Settlement pass on 52,000 synthetic buildings: 0.3 s, at most every 30 s, in the gatherer.
- Security: `/dcs_files` serves one fixed name, theatre `[A-Za-z0-9_]{1,64}`, resolved path stays
  under `Mods/terrains` (symlink escape tested), 4 MiB cap, read-only. Lua splices are validated
  `%d` only (box sides 1–6000 m, high corner above low, in schema and Hook); type names and theatre
  stripped to `[%w_]`; bodies capped (1 KiB request, 500 objects).

## Findings

- **F1 (resolved, D3):** `towns.lua` place points answer `nearest_settlement` until an outline
  exists. A village absent from `towns.lua` stays unknown until its cell is searched.
- **F2 (resolved, D4):** outlines no longer make an area check "cannot look"; probe points test
  buildings in DCS (`SEGMENT`, ≈ 10 µs each).
- **F3 (unflown):** scenery call cost (≈ 6 ms at the 500 cap, from P1), points vs bounding boxes,
  `wslpath` in the Windows run script, building words beyond Syria. The trace measures them.
- **F4 (pre-existing):** the one-law gate fixture test fails on `main` too.
- **F5 (known limitation, accepted 2026-12-29):** without OSM `landcover`, forest hides no
  area-check target; no scripting call sees trees
  (`aircraft-layer/research/2026-09-29-tree-los-probe-results.md`). OSM opt-in (WM-M16); a
  DCS-native source is open in X-B32.
- **F6 (resolved by D5, S6):** the lattice-sized sphere left cell corners unsearched (5 m sample,
  300 Syria cells per depth: 112 leaves ≤ 0.4 %, 193 depth-5 cells ≤ 3.1 %, 132 depth-6 cells
  ≤ 39 %), never searched again. Now a `BOX` from the cell's corners + 5 m;
  `test_box_holds_the_whole_cell` checks depths 4–6.
- **F7 (unflown, D5):** first gather flight: `scenery_answer` `objects` > 0 over towns (P1: 438 in
  873 m), no `failed`. If BOX returns nothing, cells are still recorded as searched: going back to
  a sphere means deleting `scenery` rows and coverage from `<theatre>-full-probe.sqlite`.
