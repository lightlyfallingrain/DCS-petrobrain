# BL-W19 — mission phase for Lua rules: explore notes

Roadmap: `body-layer/ROADMAP/BL-W19.md`. Baseline `835de604` (experiment/codex).

## Need

Mission phase is tracked every poll (`MissionPhaseTracker`, `body.py` runner) but nothing in a
sortie reads it. User direction 2026-12-23: *"expose mission phase to lua rules. The rules can then
use it as necessary."* Rules decide what to do with it; this work only exposes it.

## Accepted decisions (user, 2026-12-23)

- **U1 — read + change trigger.** `param.mission_phase()` for reading, plus a new trigger that fires
  when the phase changes, so a `when.trigger` handler can act on it unprompted.
- **U2 — phase + last waypoint.** `param.mission_phase()` returns `"departure"`, `"return"` or `nil`;
  `param.waypoint_reached()` returns the last route waypoint index reached, or `nil`.

## Facts found

- Phase vocabulary today is only `DEPARTURE` (takeoff waypoint) and `RETURN` (landing waypoint)
  (`mission-interpreter/src/schema/build.py` `_build_mission_phases`). No new phase names in scope.
- Reaching a waypoint = within `WAYPOINT_CAPTURE_RADIUS_M` (3 km placeholder) of it; the index only
  advances (`belief/mission_phase.py`).
- The tracker lives on the perception runner (`body.py` `mission_phase_tracker`), rebuilt per
  mission; rule `param.*` reads go through `ActionContext.console` (`rules/actions.py` `PARAMS`).
- Ownship position is crew knowledge; no truth leak.

## Non-scope

New phase names, changing the capture radius, the brain tool (`get_situation` in `BRAIN_TOOLS`),
any shipped rule that uses the phase (none requested).
