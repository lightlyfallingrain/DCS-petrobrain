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

## Accepted after alignment (user, 2026-12-23; see `alignment.md` F1, F2, F5, F6)

- **U3 — fix the same-base ramp reading in this work.** A mission that starts and ends at one base
  must not read "return" on the ramp; "departure" must appear. Smallest sufficient tracker fix.
- **U4 — the first phase fires the trigger.** `nil` → first phase fires once, like any change. A
  mission restart resets to `nil` silently, then fires again when the new phase arrives.
- **U5 — a waypoint trigger too.** A second trigger fires when the last-reached waypoint advances.
- **U6 — `waypoint_reached()` counts Petrovich's held waypoint list** (the one `waypoint.get` /
  `waypoint.fly_to` use, replaced by the pilot's Send). The phase itself stays from the mission
  file's route.
- Open, asked at close: whether BL-W19 closes on merge or stays open for the brain half (F8).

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
