# Wingbrain hold position

Architect · c281e404193d64a06965677f246c1dc81a36abd5 · **DESIGNED FOR CIRCLE**

Cover E1 and the applicable E4 expectations from [alignment](alignment.md). “Hold position” and “hold position circle” address wingmen normally. Each recipient circles a temporary steering waypoint placed at its own position when DCS applies the order. Rejoin, replacement goals and lease expiry end the hold through existing paths.

## Design

1. Register a `wingman_hold_position` speech rule in the Wingbrain category with `hold position [circle]`. Invoke `wingman.hold_position([wingman])` and read back a circle request only on successful queueing. Reuse normal addressing and managed element cleanup. Keep the existing special Three/Four handling limited to its current commands. Test full-consumption matching so “hold position hover” cannot queue a circle.
2. Add a fieldless `hold_position` command and goal alongside the existing `hold`. Use the same name through the Lua action registry, Body command parser and resolver, Aircraft wire schema, and hook dispatch. Standard identity fields remain required. Send no position or speed fields. Legacy explicit holds and fly-to arrival holds retain their prior semantics. Ordinary command adoption gives a repeated request a fresh lease and center, while a heartbeat preserves the existing center.
3. In the hook, reuse the individual-controller `Mission` helper with an optional waypoint task list. Use one temporary Turning Point whose `ComboTask` contains an `Orbit` with `Circle` pattern and explicit center. Sample the live unit point and horizontal speed at application. Reuse the category speed and BARO altitude bounds. The waypoint and Orbit use the same coordinates, altitude and positive speed. Validate the airborne unit and samples before replacing its live task or clearing prior steering. Reuse goal leases, including the rule that failed application earns no lease for the requested goal. Keep the new waypoint fixed and leave the mission's original route available to DCS on rejoin.
4. Update the rules API and pilot command reference and verify the command-map manifest. Use runtime rule registration for speech anchors. Change audio sources only if the existing recognition checks establish a gap.

## Verification

- Exercise Lua speech matching, radio addressing and wire conversion. Check both spellings, a group order with distinct per-unit centers, and rejection of the full hover phrase. Verify command and wire parsers reject unexpected fields.
- In the mission-hook double, inspect the waypoint and embedded Orbit. Cover helicopter and airplane speed clamping, fixed center across heartbeats, replacement of steering, rejoin and lease expiry. Keep existing arrival hold assertions. Check that failed activation does not strand a previous goal or steal its release clock.
- Run Body and Aircraft changed-file checks and full suites, plus Audio checks if its sources change. Check Lua 5.1 outer scripts and the bridged chunk through the hook harness, and run the command-map check. The same-position waypoint and Orbit composition is documented but unflown, as recorded in [investigation](investigation.md). Report that limit. No live check was agreed.

## Decisions Requiring User Input

**U1. Hover** — E2, E3 and E5 depend on stop and stationary heading control the existing DCS evidence does not establish. Exact hover remains pending. If an approximation is acceptable, obtain agreement on drift and heading behavior before designing it. This decision does not block the circle slice.
