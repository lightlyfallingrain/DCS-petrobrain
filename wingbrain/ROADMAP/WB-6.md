# WB-6 — Attack control: engage a given unit, with a given weapon if possible

- [x] **WB-6 — A wingbrain can make its wingman engage one given unit, chosen by DCS id or
  similar, and choose the weapon if DCS allows it.** #status/done Filed 2026-11-19 from
  `docs/concept/wingbrain.md`, "Attack control". Mechanism: `[[WB-1]]`.

  > *"We need to be able to specify which unit(s) AI wingman is to engage. Preferably by setting a
  > certain unit by DCS id or something like that. It is ok to break no-omniscience rule to
  > accomplish this. We need to get AI to engage that target. If possible control *how* AI engages
  > it, but likely that is outside what we can do from lua."*

  **The no-omniscience exception is narrow:** it covers handing DCS the unit's id so the AI
  engages the right thing. Which units a wingbrain knows about still comes from its belief
  (`[[WB-5]]`, later `[[WB-10]]`).

  **Done 2026-12-25** (`plans/wb-6-attack/plan.md`): `attack` goal by DCS unit name; a named weapon
  is used alone, otherwise the first carried of ATGM, cannon, rockets; ends when the target burns
  (Petrovich's fire threshold), dies or disappears, no time limit. Trigger is the debug API; the
  player's "set target"/"engage" is `[[WB-7]]`, which also decides on reporting a dropped order.
