# BL-16 mode 1 card: sortie-12 safety fixes (2026-12-01, sortie 13)

Published card: https://claude.ai/artifact/DoctrbonDNRc9o5G361A7v (version 1). This file is the source. Flown before review, as with
sortie 12.

**Branch:** `feature/bl16-lift-vector-law`, tip `11f94783` or later.
`git checkout feature/bl16-lift-vector-law && git pull`. Redeploy as usual. Restart DCS, the
collector and body-layer. Both debug flags on. Air start at ~300 m AGL, ~200 km/h IAS, flat ground.
SAU on.

**What changed (diagnosis `debug-2026-11-30-s12.md`, causes A and B):**
- **A:** the protective terrain logic can no longer pull the aircraft down. It may only raise the
  climb demand, and a routine descent or level-off can no longer set it off. This bug caused the
  loss of control, the collective dropping to minimum, and the nose push.
- **B:** new limits:
  - the vertical pull-down is held to about 0.3 g below level;
  - the bank target is capped: 28° in ordinary turns, about 48° in breaks;
  - the slip-ball pedal is ignored at low g;
  - the engine-power limiter can no longer drag the climb plan down with a falling aircraft.

**Not fixed yet (the design batch, next):** routine descents can still be too fast mid-way. The 8 m/s
sink cap is not in yet. Also still open: speed change during a climb or descent, the pitch-up when
slowing, the pedal at level-off, and the IAS offset. Don't judge these here beyond noting them.

**Pass line:** height within 10 % of the set AGL, temporarily.

| block | do | expect | record |
|---|---|---|---|
| **R (prize)** | At ~200 km/h, "altitude 500" from 300. When almost there, "altitude 300" | No loss of control. Collective eases down instead of dropping to minimum. Wings stay near level, nose gentle. Settles at 300 within 10 % | Lowest g felt; any yaw or bank excursion; overshoot |
| D | At ~200 km/h: descend 300 → 200, then 200 → 100 | No nose push at the start, no collective-to-minimum. Sink may still be quicker than 8 m/s mid-way (known) | Peak sink; level-off overshoot |
| L | At ~200 km/h, climb 100 → 300 | Level-off calm, overshoot within 10 % | Overshoot; any yaw at level-off |
| B | A right and a left break at ~220 km/h, height to spare | Same as the sortie-11 pass. The bank target is now capped near 48°. Say if the breaks feel shallower | Breaks unchanged? |

**Bring back:** the logs (`aircraft_layer_flight_trace.log`, `aircraft_layer_debug.log`) plus one
line each:
- R: control kept?
- D: nose push gone? peak sink?
- L: overshoot.
- B: breaks unchanged?

Anything that surprises you is worth more than anything on this list.
