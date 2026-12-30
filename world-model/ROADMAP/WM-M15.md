# WM-M15 — Roads, airfields and beacons from DCS without a theatre build — CLOSED

**Closed 2026-12-29.** Merged from `feature/wm-m15`, integrated by user direction on self-review
(non-agentic workflow). Verdict: `plans/wm-m15/review.md`.

- [x] **WM-M15 — roads gathered in flight; airfields and beacons from DCS at mission start.**
  #status/done · raised 2026-12-28 (user, [[WM-B21]])

  Why: today's road network comes from a 2.25 GB `.routes` file (Syria) parsed in the theatre build.

  Scope: roads by `land.getClosestPointOnRoads` from lattice points, asked in parts under their own
  throttle (D1), chained into lines; the `.routes` fallback was dropped because the P1 snapped points
  already lie on DCS roads (research note below). Airfields and runways from `world.getAirbases()`
  once per session: all category-0 bases are stored, runway-less ones tagged helipad and skipped by
  nearest airfield (D2). Navaids from `beacons.lua` via the collector. Design: `plans/wm-m15/plan.md`;
  evidence: `world-model/research/2026-12-28-wm-b21-p1-gather-probe.md`.

  Depends on: [[WM-M12]].

  Open (review F1): elevation, scenery and roads take equal turns, so heights get 1/3 of calls while
  roads have work; revisit if a gather trace shows heights falling behind the aircraft.

  Known limitation (review F3): a store that also holds a theatre build has each airfield twice.
