# 2026-12-29: first Mi-8 Mode 1 debug flight (DCS World video game add-on, BL-21)

Branch `feature/bl-21-mi8-mode1`, instant action, about 160 km/h, 880 m AGL, SAU pitch and roll on.
Raw data: `logs-2026-12-29/mi8-mode1-first-flight/` (not committed).

## The user's words

> the cyclic keeps moving in a circular motion. This happens in Mi-24 as well when SAU is active and
> causes similar oscillation. In Mi-24 the solution is SAU off, which we cannot do here.
> What works with SAU on, is holding the cyclic *still*, allowing SAU to stabilize attitude. If a
> correction is needed, then a movement and holding still.

## Flown

| Mission time | What | Result |
| --- | --- | --- |
| 111 to 193 s | User flying, cyclic still | Bank within 1.2°, nose within 1.1° for 82 s |
| 193 to 222 s | Petrovich holding heading, height, speed | Oscillation; handed back by command, no limit reached |

## Read from the trace

- Cyclic circling: pitch and roll arguments 92° apart, period 1.23 s, about 0.25 to 0.29 each way.
  Roll rate about ±13 °/s, pitch rate ±6 °/s. Steady size from the first seconds, not growing.
- A second, slow nose swing grew to about ±6° (period about 8 s).
- Rotor about 97 %. SAU lamp argument 783 read 0.98 with its brightness argument 870 at 0.
- Take, spoken "I have controls" (heard as "I have a controls", matched) and handback worked.

## Found before the take

- The body layer waited for a reset echo from ED's AI pilot, which the Mi-8 does not have, so every
  flight command would have been refused. Fixed on the branch.
- The normal audio path is silent in the Mi-8 (no intercom panel reported); flown with local playback
  and a joystick talk button.
