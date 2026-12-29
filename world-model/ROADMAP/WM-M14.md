# WM-M14 — Settlements from gathered buildings — CLOSED

**Closed 2026-12-29.** Merged from `feature/wm-m14`, integrated by user direction on self-review
(non-agentic workflow). Verdict: `plans/wm-m14/review.md`.

- [x] **WM-M14 — settlement outlines from DCS building positions, named from `towns.lua`.**
  #status/done · raised 2026-12-28 (user, [[WM-B21]])

  Why: "near X" needs settlements without OSM.

  Scope: `world.searchObjects(SCENERY)` per cell in a box (D5), capped per call (a truncated cell is
  split one level deeper); buildings clustered into outlines, provisional until a cluster's cells are
  all covered; names from `towns.lua`, read once per theatre by the collector from the DCS install,
  read-only; `towns.lua` places answer "near X" before outlines exist; area-check probe points test
  buildings in DCS instead of settlement outlines. Design: `plans/wm-m14/plan.md`.

  Depends on: [[WM-M12]].

  Agreed live check (user, 2026-12-29): the first gather flight shows whether `world.VolumeType.BOX`
  returns scenery (review F7); if not, go back to a sphere.

  Known limitation (user, 2026-12-29): without OSM landcover, forest hides no area-check target
  (review F5; [[WM-M16]], [[X-B32]]).
