# WB-5 — Shared belief: wingbrains use Petrovich's belief

- [x] **WB-5 — Until wingbrains detect for themselves, each one uses Petrovich's belief from the
  player's aircraft as its own.** #status/done Filed 2026-11-19 from `docs/concept/wingbrain.md`,
  "Wingbrain perception, detection and belief", stage 1. Needs `[[WB-2]]`.

  > *"Stage 1: simply share Petrovich's belief from player aircraft. This is required for commands
  > from player stage."*
  >
  > *"until 5 is build, simply use belief from player aircraft Petrovich"* (concept, "Goals")

  It is what lets the player name a target to a wingman in `[[WB-7]]`: the target is a contact
  Petrovich holds. Replaced by each wingbrain's own belief in `[[WB-10]]`.

  **Decided 2026-12-24** (`plans/wb-5-shared-belief/plan.md`): each wingbrain holds Petrovich's
  `ContactStore` itself as its `belief`, read only, the same type WB-10's own store will be, so
  WB-7's target resolution does not change when WB-10 replaces it.

  **Done 2026-12-24** (merged into `experiment/codex`, DoD self-review).
