# Aircraft layer

Live DCS video-game telemetry and simulator I/O. Python stdlib service and Lua 5.1 scripts; no other subproject imports.

## Constraints
- DCS telemetry and world-object feeds are raw observations, not crew belief. Preserve distinct simulation/receipt timestamps, units and unknown values; pause behaviour must be measured, not inferred.
- Throttle export in the actual frame callback; do not assume event-return timing or pause semantics.
- Keep command listeners loopback-only, LAN requests shape-validated and bounded; no remote code execution. Keep simulated control computation local to Lua; send goals, not raw axes, from body-layer.
- Maintain one numbered desired-state channel and one current flight-law implementation. Read `dcs-export/Petrobrain/flight_desired.lua`, `flight_control.lua`, `flight_law_one.lua` and `flight_profile.lua` for current semantics; do not resurrect superseded implementations.
- Preserve mission-start identity and stale-key handling. Keep readback and wire schemas consistent across Python/Lua.
- Edit canonical deployed-script sources only; deployment uses WORKFLOW.md.
- Lua locals must be defined before use. Inspect bytecode globals when testing scope changes. Parse embedded scripting chunks separately.

## Commands
From repository root:
- `.claude/scripts/subproject-checks.sh aircraft-layer --verify`
- `.claude/scripts/fast-tests.sh --full aircraft-layer`
- Syntax-check changed Lua with `luac5.1 -p`, including extracted embedded chunks.

Use synthetic fixtures and real loopback services for automated wire tests. Live DCS acceptance must include moving and paused states, as applicable.

## References
`WORKFLOW.md`, `RUN.md`, `src/schema/`, `src/collector/`, `src/api/`, `dcs-export/`, relevant research and ROADMAP entries.
