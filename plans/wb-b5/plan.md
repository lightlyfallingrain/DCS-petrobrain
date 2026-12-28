# WB-B5 addressed waypoint breaks

Architect reviewed `936f9a8f62e6bd4a8ba2f2cf20b84bb98d8426be`. **READY TO IMPLEMENT**. The existing per-recipient command queue and WB-3 `fly_to` goal can carry the accepted maneuver. The [Mi-24P probe](../../wingbrain/research/2026-12-18-wingman-flight-control.md) observed one-shot waypoints at 1.5 km and automatic rejoin.

## Design

1. Register one wingman Lua speech rule for `break <direction:left|right>`. Send a validated body-layer-only `break_turn` command with a required left/right direction through the existing wingman action and recipient filter. Read back the accepted request, for example “Break left requested.”, using the existing acknowledged-recipient path. Queue acceptance is the readback boundary.
2. On the wingbrain poll thread, resolve the command using that wingman's latest sampled position, true heading, grid correction, speed, and MSL altitude. Add the grid correction to the heading, then offset by −90° for left and +90° for right. Place the waypoint along that bearing using DCS x as north and z as east. Use the existing arrival radius plus a bounded tuned margin, default 1,200 m, for a 1,500 m leg at defaults. A positive margin keeps the point outside the rejoin radius with supported tuning.
3. Build the ordinary `fly_to` goal with `then="rejoin"`, current MSL altitude, and the larger of 200 km/h and the sampled speed rounded to command precision. The angle and speed floor are the fixed command semantics. Apply the existing wire limits and honor the mission hook's aircraft-category clamps. Missing or non-finite required telemetry or an out-of-range waypoint leaves the existing goal intact. Ignore prior commanded speed, heading and altitude for the calculation. Use normal goal adoption, supersession, arrival and rejoin. The aircraft wire command remains `fly_to`.

## Verification

Exercise real Lua matching and radio recipient filtering for both directions, a whole-flight call and a missed call. Verify the delivered goals use each recipient's grid-corrected heading, current altitude, and speed below and above the threshold, including a prior speed goal. Exercise missing telemetry, arrival/rejoin and a subsequent overriding command through existing fixtures. Generate and check body defaults and check the command map. Run the body-layer verification and full suite. Live DCS turn direction, bank and acceleration remain under DCS control. Close formation can produce the opposite initial turn, as observed in the probe.

## Decisions Requiring User Input

**U1 Maneuver and exit.**
**Answered:** Use a waypoint ±90° from current heading, with automatic rejoin.

**U2 Speed.**
**Answered:** Accelerate to at least 200 km/h when slower and retain the sampled current speed when faster, subject to existing simulator limits.

Next, implement the body-layer rule, command resolution and regression coverage.
