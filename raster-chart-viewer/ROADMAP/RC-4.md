# RC-4 — HQ chart layers: a drawing API for sheets HQ lays on the 32m chart

- [x] **RC-4 — HQ chart layers. A caller (the Mission Interpreter, later) lays a sheet of
  transparent film onto the 32m chart through a generic REST API that takes DCS map coordinates.
  It draws circles, lines and text in red, blue or black. The sheet arrives whole, slides on, and
  is then an ordinary layer. Underneath: a shared coordinate library (`dcs-coords`) and a Syria
  32m chart-pixel <-> DCS x/z fit good to ~100 m.** #status/done
  **Merged 2026-12-14 as `7d07564f`** (`feature/hq-chart-layers`, DoD PASSED).
  Filed 2026-12-10 by user direction, after RC-3's mouse-button stage. *"Use normal workflow for
  this."*

  **Resumed 2026-12-14** after a hold from 2026-12-12. The navaid check passes under U21: 19
  navaids on 8 paper sheets, median 538 m, max 1808 m, with the graticule reader rebuilt that day
  (`plan.md`, "U20 correction 6"). Batch reviews are in and fixed.

  **Desk check passed 2026-12-14** (U23): *"latitude 33N has several circles that are about 1km too
  far north. All others seem to align well. We can live with that, use as it is."* The ~100 m in
  this entry's first lines is the typical figure (55 m median over the printed minute ticks), not a
  bound: one tick in ten is more than 210 m off, and 33N is the known, accepted weak spot.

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
  5. acceptance, at the desk only (U22, 2026-12-14: no in-flight check is possible).

  Out of scope: MI's "send" button and flight-plan editing ([[MI-B10]]); the other terrains' fits
  ([[RC-B5]] Caucasus, [[RC-B6]] Afghanistan, [[RC-B7]] Kola); the 64m tier ([[RC-B2]]).
