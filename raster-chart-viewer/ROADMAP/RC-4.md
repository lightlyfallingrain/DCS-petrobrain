# RC-4 — HQ chart layers: a drawing API for sheets HQ lays on the 32m chart

- [ ] **RC-4 — HQ chart layers. A caller (the Mission Interpreter, later) lays a sheet of
  transparent film onto the 32m chart through a generic REST API that takes DCS map coordinates.
  It draws circles, lines and text in red, blue or black. The sheet arrives whole, slides on, and
  is then an ordinary layer. Underneath: a shared coordinate library (`dcs-coords`) and a Syria
  32m chart-pixel <-> DCS x/z fit good to ~100 m.** #status/open
  Filed 2026-12-10 by user direction, after RC-3's mouse-button stage. *"Use normal workflow for
  this."*

  **On hold since 2026-12-12** (user: *"hold the map calibration. Write finding down and leave to
  wait. We will come back to this."*).
  - Done: Stage 2.5 (runtime fit and navaid gate) and U21.
  - Not run: the re-scored gate.
  - Where to resume: `plans/hq-chart-layers/implementation.md`, "On hold, 2026-12-12".

  The concept, in the user's words (`plans/hq-chart-layers/explore-notes.md`):

  > *"own flight, friendly flights, enemy positions, friendly positions, etc on own layers that
  > user can toggle on/off. Like large sheets of tranparent film to lay on top of map to get an
  > understading of the overall situation. ... These extra layers would simply be HQ provided
  > information that a mission planner has already drawn for us."*

  The plan is `plans/hq-chart-layers/plan.md`, and the goal check is
  `plans/hq-chart-layers/alignment.md`. Stages:
  1. the `dcs-coords` library, with world-model and body-layer migrated to it;
  2. the Syria 32m fit, gated on a DCS-feature check against runways, beacons and junctions;
  3. the server API with a sheet store;
  4. the page: HQ marks, text, pickup, bin;
  5. acceptance, at the desk and in flight.

  Out of scope: MI's "send" button and flight-plan editing ([[MI-B9]]); the other terrains' fits
  ([[RC-B5]] Caucasus, [[RC-B6]] Afghanistan, [[RC-B7]] Kola); the 64m tier ([[RC-B2]]).
