## Design verdict

Architect reviewed `b4742d2c36a104f5061f275f2c894b4040e34431`. **READY**. Implement the callable simulated wingman maneuver from the alignment verdict and include both aircraft's current horizontal ground speed in the read API.

## Design

- Add an actor-scoped `param.wingman_flight()` reader through `ActionContext`. Return a fresh Lua table of available own and flight-lead true headings in degrees, MSL altitudes in metres, horizontal ground speeds in km/h, and the signed formation right offset. Return `nil` without a valid wingman scope. A missing measurement stays `nil` and speed availability does not gate the maneuver. Keep raw positions and host objects outside Lua.
- Read staged formation assignments and live wingbrain state through the existing manager, using its current mission roster and world-sample freshness check. Lead means flight slot 1 for the zag. Use accepted ownship telemetry when the player leads and the corresponding wingbrain state when an AI leads. Use `hypot(vx, vz)` for Wingbrain ground speed and existing horizontal ground speed for the player, with unit conversion to km/h where needed. `WingmanState.speed_mps` includes vertical speed. Keep speed out of the zigzag commands.
- Prefer the assigned formation `right_m` when available. For native formation, project the live displacement onto the flight lead's right axis using the existing DCS position and true-to-grid heading conversion. Missing geometry prevents starting. A centered slot follows the requested left branch.
- In `wingman.lua`, register `fly-zigzag` as a custom wingman entry whose handler is the local `fly_zigzag` function. `zig` and `zag` are wingman custom triggers. Detach and queue the first zig immediately. Keep one active count and side per scoped flight number. A second start while active leaves the original chain in progress. Bind each action explicitly to the wingman number. The runtime already restores the same actor for delayed delivery. Guard phases and discard pending progress when its actor is lost or replaced. Reload already discards pending timers and local rule state.
- Read current state again for each leg. Zig uses own heading and altitude. Zag uses lead heading and altitude. Wrap whole-degree headings and keep whole-metre altitude goals within the existing action bounds. Count each successful leg and use the exact user-authored distances, angles, and simulation-second delays. If required telemetry disappears mid-run, clear progress and rejoin the still-addressable wingman. The sixth leg queues its zag flight goal followed immediately by rejoin, which can supersede that goal before visible movement.

## Verification

Exercise the shipped Lua rule with the sandbox and existing scoped timer dispatch. Cover both sides, a centered slot, heading wrap, the 50 m floor, changing lead values, independent runs, and unavailable telemetry. Check the first leg occurs at dispatch, early ticks have no effect, subsequent legs deliver at successive three-second deadlines, and exactly six legs precede rejoin. Verify horizontal speed with nonzero vertical velocity and confirm both speeds are read-only. Run the existing Body Layer checks.

## Decisions Requiring User Input

**Answered.** The user specified the behavior and requested speed in the read API. The custom entry is explicitly callable by wingman rules. There is no automatic activation or radio phrase in this stage. True heading and MSL altitude follow the existing flight-goal conventions.

Next action is implementation and independent review.
