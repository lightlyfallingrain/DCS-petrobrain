# BL-W19 — alignment

Role: Goal Aligner (pre-design). Assessed revision: `98abf973`.

## Goal check

**Verdict: CONCERNS** (approve with concerns). The goal is user-directed and small, and it reuses `PARAMS` and `EffectorTrigger`.

### Expectations

- **E1** Rules read `param.mission_phase()` (`"departure"`/`"return"`/`nil`) and `param.waypoint_reached()` (last route index reached, or `nil`) (U2).
- **E2** A `when.trigger` handler runs once for each real phase change (U1).
- **E3** Values come only from Petrovich's own position against the mission route, with no DCS truth he could not perceive. E3 holds.
- **E4** (inferred) The phase matches the player's sense of the sortie: departure when outbound, return when heading home.
- **E5** Conventions follow the existing `param.*` calls and `waypoint.get`: lower-case values, `nil`, 0-based indices.

### Findings

- **F1 (E4)** `update()` jumps to the **highest** unreached waypoint within 3 km. On a round trip from one base, the landing waypoint is in range at spawn, so the phase reads `"return"` on the ramp, "departure" never appears, and the trigger fires before takeoff. The code behaviour is fact (`mission_phase.py`, the skip test); that same-base missions are common is inference.
- **F2 (E2)** Phases arrive only with the full MI reading on ground starts. The phase goes `nil`→`departure` when that reading lands, on the ramp, at a moment set by MI's response delay rather than anything the player does. `mission-start` handlers always read `nil`. Existing triggers do not fire on mission start or reset. Sources: `briefing.py` `run_full`, `body.py` 4141-4180.
- **F3 (E1)** Air starts and adopted missions load the route only, so the phase is always `nil`. Source: `briefing.py` 511-531.
- **F4 (E1)** When the full reading lands, the tracker is rebuilt from -1, so `waypoint_reached()` can go back, for example from 0 to `nil`. Source: `body.py` 4167-4180.
- **F5 (E5)** The tracker indexes the `.miz` route, but `waypoint.get(i)` indexes Petrovich's held list, which the pilot's Send replaces. After a Send the two indices can differ. The tracker's 3 km "reached" also differs from `fly_to`'s overflight. Sources: `body.py` `_load_route_waypoints`, `_on_waypoints_changed`.
- **F6 (E2)** With two phases, the trigger fires at most twice per mission and stays silent along the route between them. Whether reaching a waypoint also fires is not decided.
- **F7 (invariant)** `WAYPOINT_CAPTURE_RADIUS_M` is a plain `Final`. Once rules act on it, it needs the bounded tuning mechanism. Moving it there at the same value is not a radius change.
- **F8 (scope)** `get_situation` is still not in `BRAIN_TOOLS`, so the brain's half of BL-W19 stays open.

### Questions only the user can answer

1. F1: fix the same-base reading now, or document it as a limit?
2. F2: should the first resolution after mission start fire the trigger? Should a restart fire nothing?
3. F6: should reaching a waypoint fire a trigger, or is that out of scope?
4. F5: should `waypoint_reached()` follow the `.miz` route or the held list?
5. F8: close BL-W19 on merge, or keep it open for the brain?

The Architect should handle F3, F4 and F7.
