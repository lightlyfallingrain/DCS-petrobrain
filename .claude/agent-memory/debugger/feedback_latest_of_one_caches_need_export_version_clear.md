---
name: latest-of-one-caches-need-export-version-clear
description: aircraft-layer collector.cache "latest of one" caches silently serve a cross-mission stale sample unless cleared on export_version; a recurring bug class, not a one-off
metadata:
  type: project
---

`aircraft-layer/src/collector/cache.py` holds several "latest of one" caches
(`TelemetryCache`, `WorldObjectsCache`, `PetrovichIndicationCache`, `PetrovichWheelCache`,
`AiPilotWheelCache`, `FlightControlCache`, `FlightDesiredCache`, `SightServoCache`, ...). Only
`WatchedArgsCache` had a `clear()`, called from `collector.server._handle_line`'s
`"export_version" in data` branch (the signal `Export.lua` sends once per connect/mission
(re)start). Every other cache of this shape kept serving the **previous mission's** last-known
sample as `/latest` until the new `Export.lua` session's own first per-frame push happened to
overwrite it.

**Why:** found 2026-11-30 debugging "SAU off/on does not work after a mission restart"
(`plans/flight-lift-vector/debug-2026-11-30-sau-restart-2.md`). A stale `GET
/flight_desired/latest` sample (the old mission's `fd_mode="m1"`) raced body-layer's own
freshly-reset belief mirror (already at the "off" default) and fired a mode-authority edge
(`controls_to_petrovich_edge`/`controls_to_player_edge`) for a change that never happened this
mission — which then occupied the SAU effector trigger, so the player's real subsequent take was
swallowed as a no-op (`fire_trigger`'s D1 "already running -> mark pending" semantics). A first
debugging pass on this exact symptom (`debug-2026-11-30-sau-restart.md`, the `blind_write`/
`read_args` fix) did not find this — it fixed a real but different defect in the same area.

Fixed by giving `AiPilotWheelCache`/`FlightControlCache`/`FlightDesiredCache` the same `clear()`
`WatchedArgsCache` already had, called from the same `export_version` branch. Every downstream
consumer already treats a missing/`None` sample as "nothing received yet, leave state
unchanged" (`body.advance_flight_authority`'s own docstring states this convention explicitly),
so clearing is a drop-in correct fix with no new code path needed on the body-layer side.

**How to apply:** any *new* "latest of one" cache added to `collector/cache.py` for a per-frame
status feed (mode/state mirrors especially — anything body-layer compares poll-to-poll for an
*edge*, not just a level) should get a `clear()` and a line in the `export_version` branch
alongside the others, by the same reasoning, rather than waiting for this to be found live a
third time. A cache that is only ever read as a level (not diffed across polls) is lower risk but
still worth the same treatment for consistency — telemetry/world-objects caches are the one
exception already covered by `body-layer`'s own `t_sim`-baseline staleness check instead.
