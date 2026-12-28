# WB-B5 break turns

## Goal check

Goal Aligner reviewed `852c861024a4e7e66f1b123c9f113f5b8deb67d0`. **ALIGNED** for an addressed break. The player needs to direct a wingman to maneuver promptly to a specific side.

- E1. WB-B5 requires “<callsign> break left” and “<callsign> break right” over the radio.
- E2. Under the existing Wingbrain radio contract, “Two” reaches only Two and “Flight” addresses eligible recipients. A missed call causes no maneuver. A readback reflects what the wingman can do. Petrovich’s intercom controls remain separate (WB-4 and `docs/concept/wingbrain.md`, radio section).
- E3. I infer the player cares about the initial turn relative to each recipient’s current nose. A stock addressed break fits this purpose. WB-B5 specifies no angle, duration or follow-on task. DCS can own these for its native break.

The [Yak-52 manual, p. 177](https://www.digitalcombatsimulator.com/upload/iblock/c7e/DCS%20Yak-52%20Manual%20EN.pdf#page=177) documents individual breaks. Mi-24P availability and callable addressed dispatch remain unverified. The supplied VAICOM example modifies the game installation, which Petrobrain treats as read-only. WB-B4’s flight-wide exception applied to Cover Me alone (E2). The [Mi-24P steering probe](../../wingbrain/research/2026-12-18-wingman-flight-control.md) observed a 330° left turn toward a waypoint 30° right in close formation. A waypoint’s bearing alone cannot establish E3.

Next, establish whether a permitted addressed break can reach the wingman even during an existing task. If only waypoint steering is available, ask whether the player accepts best-effort direction and DCS-controlled turn intensity, and whether to rejoin after a short leg or keep flying the new heading until ordered otherwise. Neither fallback is an accepted decision.
