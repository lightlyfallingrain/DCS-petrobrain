# BL-16 mode 1 re-fly card, after the sortie-3 fixes (2026-11-30)

Published card: https://claude.ai/artifact/Gr5e3whH5tefWkWiyvqaQ6 (version 3). This file is the source.

**Branch:** `feature/bl16-lift-vector-law`, tip `475fab6d` or later. The flight code changed since
`bd4e00e9`, so pull. Then the usual redeploy, restart DCS, the collector and body-layer, both debug
flags on, and keep body-layer's terminal output. Air start at 150–300 m AGL over flat ground.

**Not on this card:** the hover commands (`[[BL-B144]]`).

| block | do | expect | record |
|---|---|---|---|
| **C1 (prize)** | From 160 km/h at ~150 m: "speed 50", then "speed 30", then "speed 0", each held 30 s | Height held at every step. Pedal at the stop and still sinking → he speeds up toward 60 km/h himself. Never below 50 m | Height lost at each step; self speed-up? |
| V1 VRS | A descent of ~100 m at ~40 km/h, then from a hover, both from ≥ 200 m | Sink ≤ 4 m/s at 40 km/h IAS, ≤ 2 m/s in the hover, easing between; no runaway; levels off | Peak sink; any VRS signs |
| A1 SAU | Take, hand back, take, hand back | Take: H, K, T, ALT and stops off. Hand-back: H, K, T and stops on. Each button pressed once (~0.5 s), no repeats | Wrong channels; repeats |
| B1 breaks | Right break at ~190 km/h, then left | Bank above 40° is accepted; no pitch wobble or bank swing; right should look like left (BL-B146; asymmetry `#needs-flight`) | Wobble right vs left |
| C2 hover turns | At speed 0: +45°, −45°, +90° | Pedal turn, bank within a few degrees, ≤ 10 s per 45°, height held | Bank, time, yaw near the stop |
| C3 slow climb | ~50 m climb at 30 km/h or in a hover | Slow climb while right pedal is left; less or none near the stop; no left yaw | Rate; yaw |
| D1 cruise climb | ~100 m climb at ~170 km/h | As in sortie 3: clean | Anything different |
