# WM-M14 — Settlements from gathered buildings

- [ ] **WM-M14 — settlement outlines from DCS building positions, named from `towns.lua`.**
  #status/open · raised 2026-12-28 (user, [[WM-B21]])

  Why: "near X" needs settlements without OSM.

  Scope: `world.searchObjects(SCENERY)` per cell through the `gather` op, capped per call (a truncated
  cell is split one level deeper); buildings clustered into outlines once a cluster's cells are all
  covered; names from `towns.lua`, read once per theatre by the collector from the DCS install,
  read-only. Design: `plans/wm-b21/plan.md`.

  Depends on: [[WM-M12]]; P1 probe results for search cost per cell, dense and sparse, and whether a
  handler returning false stops the search.

  Next action: built on `feature/wm-m14` (self-review `plans/wm-m14/review.md`); integrate after the
  user's call on its findings.
