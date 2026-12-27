# BL-W19 — BL-7's phase data is unreachable in a sortie

- [x] **BL-7's phase data is unreachable in a sortie.** #status/done · Closed 2026-12-23 by user
  direction on merge of `feature/bl-w19-mission-phase-rules` (self-reviewed, non-agentic workflow).
  Lua rules now read mission phase and route progress, and the rules decide what to do with them
  (user, 2026-12-23: *"expose mission phase to lua rules. The rules can then use it as necessary."*):
  - `param.mission_phase()` — `"departure"`, `"return"` or `nil`; `param.waypoint_reached()` — last
    index reached on Petrovich's held waypoint list, or `nil` (`config/rules/README.md`).
  - Triggers `mission-phase-change` and `waypoint-reached` (`config/sequences/triggers.md`).
  - A same-base mission reads "departure" on the ramp, never "return"; the capture radius is tunable.
  - Accepted limit: the phase is always `nil` on an air start or adopted mission (route only, no
    phases).
  - Not done, closed by user direction: the brain still cannot read the phase (`get_situation` is not
    in `BRAIN_TOOLS`, `body-layer/src/belief/tool_api.py`).

Video game add-on context: Petrobrain is a hobby add-on for the DCS World flight-simulation video
game; mission phase is in-game state, nothing here touches real hardware.
