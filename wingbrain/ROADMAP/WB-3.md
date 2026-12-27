# WB-3 — Flight control: fly heading/altitude/speed, fly to a point then hold or rejoin

- [x] **WB-3 — A wingbrain can make its wingman fly a heading, altitude and speed, or fly to a
  point and then hold there or rejoin. DCS AI keeps flying formation until told otherwise.**
  #status/done Filed 2026-11-19 from `docs/concept/wingbrain.md`, "Flight
  control". Needs `[[WB-2]]`. Mechanism: `[[WB-1]]`.

  > *"Default behaviour for DCS AI wingmen is they fly formation with flight lead (player). Keep
  > that initially. Only control flight patameters when necessary. At some later stage, if ever, we
  > may build taking control of wingmen flight parameters immediately after takeoff."*
  >
  > *"If using the dynamic waypoint solution, that may mess up with the flight plan route. In first
  > phase, ignore that, let it happen. We'll fix it at some point."*
  >
  > *"Flight control modes:*
  > *- fly heading, alt, speed*
  > *- fly to a point*
  >     *- hold there (orbit or hover) or turn and fly to next waypoint"*

  Built as actions with explicit parameters, with the *when* kept in Lua rules (root `CLAUDE.md`,
  "Behaviour as actions and params").

  **Decided 2026-12-24** (`plans/wb-3-flight-control/plan.md`, U1–U4): a mode lasts until a new
  command or an explicit rejoin; a fly-to holds at the point if told to, otherwise rejoins (no
  "next waypoint" mode); `wingman.*` rule actions plus a debug-API write trigger it; every
  altitude carries its reference, AGL or MSL.

  The `wingman` rule role and command gating moved to `[[WB-4]]`.

  Route damage is accepted for now: `[[WB-B1]]`. Taking control right after takeoff:
  `[[WB-B2]]`.

  **Done 2026-12-24** (merged into `experiment/codex`, DoD self-review). No live flight yet.
