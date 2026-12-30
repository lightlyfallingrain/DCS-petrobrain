# Lua formation controls

Architect reviewed `da013eecf246c05a83cfd3c7ec0f7543f3a5f589`. **READY FOR IMPLEMENTATION**. [Aligned outcomes](alignment.md).

## Lua rule contract

Use the existing checked `wingman` action namespace. Getters return fresh action tables with requested settings, omitting unavailable fields. Setters report local acceptance. Reuse receiver scoping for per-wingman actions and preserve the existing no-argument convention on detach and rejoin.

| Call | Settings |
| --- | --- |
| `wingman.set_formation(shape [, spacing])`, `wingman.get_formation()` | Shared radio preset, with normal default spacing. Read the selected shape and spacing. |
| `wingman.set_position(wingman, forward_m, right_m [, up_m])`, `wingman.get_position(wingman)` | Signed integer metres, ±3,000 per axis, relative to lead heading and altitude. Up defaults to zero. |
| `wingman.set_lead(wingman, kind, id)`, `wingman.get_lead(wingman)` | Kind is `flight_number` or `unit_id`. Read both identifiers when known. |
| `wingman.detach([wingman])`, `wingman.rejoin([wingman])` | Detach retains the assignment and leaves formation on current course, speed and altitude when free. Rejoin cancels the independent task and resumes the assignment. |

## State and control

- WingbrainManager owns mission-scoped preset and per-member assignments. Clear assignments on removal, stop and sequence change. Validate current mission and recipients before acting. Reuse the command queue for goal changes, and use its lock and mission-matched roster for state accessed across dispatch threads. A rule can read settings it just wrote. Getters expose goals, never DCS geometry or belief.
- Use the existing preset selection for both radio and Lua. Preserve supported shapes, spacing and category checks. An accepted preset restores preset-derived offsets while keeping explicit leads and detach state. Native or paired mode starts with no known requested preset, and native slot geometry is unknown. A four-ship under Mode 1 keeps its existing defaults.
- An explicit lead or offset opts that member into leased Wingbrain guidance in every controller mode, including the shipped paired mode. Document this effect. Use the current flight lead and preset-derived offsets for unspecified fields, with the nominal second-slot offset when no built-in slot exists. The configured controller remains authoritative for members with no assignment. Keep explicit overrides suspended during independent orders and active paired-element steering. Keep old element admission and release paths intact.
- Resolve flight-slot lead identities from the accepted roster, including the player and other humans. Normalize a matching DCS ID to its in-flight slot for readback and graph validation. Reject self-follow, known cycles and invalid values. DCS ID space is positive integers below 2^53. Keep commanded recipients strictly AI.
- Detach suppresses automatic follow and player-distance separation alerts. Retain ongoing independent tasks. When free, use the existing bounded fly goal from fresh own-state values; reject detach if those values are unavailable. Keep detach effective if an independent task finishes. Explicit rejoin clears detach and restores configured guidance or native rejoin. Preserve radio element rejoin behavior and the shutdown lease release.
- Extend the existing follow wire goal with a bounded vertical offset and a distinct DCS lead ID alternative. Preserve old payloads. Census stores a read-only lead slot map independently of the AI command map. Resolve external IDs using aircraft groups across coalitions at goal installation, then check name, ID, existence and airborne state in the steer loop. An unavailable lead releases guidance. Keep lookup out of the steady steering loop and keep mission geometry inside the hook. Reuse steering clamps and apply a vertical terrain floor for custom offsets. Keep bridge interpolation numeric.

## Verification

Run the real Lua rule path, checking settings round-trip, radio preset sharing, scoped recipients, mission reset, cycles, detach through another poll and rejoin. Exercise a two-ship and retain existing four-ship and element tests. Validate wire limits, old goals, ID precision, aircraft-only resolution, external lead motion, rotation and vertical offset, and release when the lead disappears in the Lua 5.1 hook fixture. Document an example in the Lua API. Run the affected subproject checks and Lua syntax checks, then independent reviews and DoD.

DCS lookup uses the [group API](https://www.digitalcombatsimulator.com/en/support/faq/1266/) and [aircraft category filtering](https://wiki.hoggitworld.com/view/DCS_func_getGroups). Existing mission hooks already enumerate groups with these APIs.

## Decisions Requiring User Input

None. Next action is implementation.
