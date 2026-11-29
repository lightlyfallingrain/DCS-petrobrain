# BL-16 mode 1 re-fly card, after the 2026-11-29 fixes

Published card (cockpit view): https://claude.ai/artifact/Gr5e3whH5tefWkWiyvqaQ6 (version 2). This
file is the source of truth; the card is generated from it.

**Branch:** `feature/bl16-lift-vector-law`, tip `68ec93d0` or later. The flight code is unchanged
since `bd4e00e9`. In the repo root, run `git checkout feature/bl16-lift-vector-law && git pull`, then
the usual redeploy (Export.lua and the whole `Petrobrain/` folder). Restart DCS, the collector and
body-layer. Both debug flags on. Keep body-layer's terminal output.

**Not on this card:**
- the hover commands (`[[BL-B144]]`, the next item);
- a yaw-coupled simulation test, which does not exist (`[[BL-B145]]`). Yaw at the pedal stop is
  checked only in flight.

| block | do | expect | record |
|---|---|---|---|
| **D1 (prize)** ordinary climb | At ~200 m and ~170 km/h, "altitude 300", then a larger climb | Smooth climb, levels off with no full-down collective, no yaw or bank kick, no `floor_binding`, terrain demand ≈ 0 | Clean level-off? Collective drop? Kick? |
| D2 right break | "break right" at ~180, then left | ~40° bank, collective down, height spent, level roll-out, no oscillation, no hover callout | Oscillation? Callout? Height used? |
| A1 SAU | Take, hand back, take, hand back | Every take: H, K, T, ALT and stops off. Every hand-back: H, K, T and stops on; ALT stays off | Any channel wrong, which, which time |
| B1 breaks | Six breaks at 120, 180 and 250 km/h, each timed against an ordinary "turn right 90" | ~40°, nose does not rise, ≤ 100 m lost, never below 50 m AGL, no climb back | Times and heights; does 40° feel right? |
| B2 break away / low / slow | Break away at cruise; a break from 55–70 m AGL; a break from 100–120 km/h | Bank and collective ease together near the floor; the low break stays level; the slow break uses a smaller collective drop | Budget run out? Lowest AGL? Sudden pull? |
| C1 speed 50, then 0 | From 160 km/h, "speed 50" held 30 s, then "speed 0" | Nose held, little sideslip, no overshoot; the stop is gentle and settles over the ground | Nose, sideslip, overshoot, pitch, time to settle |
| C2 hover turns | At speed 0: +45°, −45°, +90° | Pedal turn, bank within a few degrees, ≤ 10 s per 45°, ≤ 8 °/s, height held | Banked? Time per 45°? Hunting? |
| C3 pedal stop | At the right-pedal stop at ~100 m, then at ~50 m AGL | At 100 m: eases collective, gives a little height, no speed-up. At 50 m: "Unable to maintain hover." once, accelerates toward 60 km/h, no climb until speed, never below the floor | Yaw held? Height given? Wrong speed-up or climb? |
| E1 terrain (needs hills) | "Altitude 100" up a slope at ~200 km/h; a ridge too steep for a normal climb | Slope: early climb at the routine pace, stays near 100 m. Ridge: a firmer, smooth pull with no full-down collective after | Lowest AGL; abrupt collective? |

Bring back the logs: `aircraft_layer_flight_trace.log`, `aircraft_layer_debug.log`, and the
body-layer terminal output. Anything that surprises you is worth more than anything on this list.
