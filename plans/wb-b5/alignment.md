# WB-B5 break turns

## Goal check

Goal Aligner reviewed `1f844b487ff05441f9bd97009f130c0d34eec337`. **ALIGNED**. The player can send addressed wingmen into a brief break and have them return to formation.

- E1. WB-B5 requires “<callsign> break left” and “<callsign> break right” over the radio.
- E2. Under the existing Wingbrain radio contract, “Two” reaches only Two and “Flight” addresses eligible recipients. A missed call causes no maneuver. A readback reflects what the wingman can do. Petrovich’s intercom controls remain separate (WB-4 and `docs/concept/wingbrain.md`, radio section).
- E3. The user accepted an addressed waypoint leg followed by automatic rejoin. The requested bearing is 90° left or right of each recipient’s current heading. A subsequent order can supersede the leg under WB-3.
- E4. The user specified a speed floor of 200, interpreted in Wingbrain’s km/h. Each recipient accelerates toward 200 km/h if slower or keeps its current speed if faster. This uses the wingman’s actual speed at the call, independent of any previous speed order.

The [Mi-24P steering probe](../../wingbrain/research/2026-12-18-wingman-flight-control.md) observed automatic rejoin and a long turn in the opposite direction in close formation. The requested bearing and speed are goals. DCS controls the actual path, bank and acceleration.

Next, design and verify E1–E4 through the existing radio and flight paths. No unresolved player decision.
