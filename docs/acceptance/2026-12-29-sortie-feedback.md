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

## Still-stick test, same mission

Cyclic held by the debug API, collective and pedals flown by the law.

| Mission time | What | Result |
| --- | --- | --- |
| 293.6 to 295.4 s | First try, stick commanded where the player had it | Void: landed 0.10 forward and 0.27 left of the command, bank to 16° left; handed back |
| 392.3 to 442.3 s | Second try, offset cancelled at the take | Calm for 50 s, no oscillation |

Second try, about 158 km/h:

- 20 s still: rates under 1.1 °/s, nose 1.0 to 1.4°, altitude within 2.1 m, speed within 1 km/h, ball within 0.07,
  rotor 97 %. Bank drifted from -3° and settled at -9.4° (nothing corrected it), so the heading turned.
- Single moves, then held still. No overshoot worth noting:

| Move (argument) | Attitude change after 1 / 2 / 4 / 6 s | Held attitude per 1.0 |
| --- | --- | --- |
| Roll +0.040 | 1.0 / 2.2 / 3.5 / 4.1° | about 105° |
| Roll -0.040 | -0.7 / -1.8 / -3.0 / -3.5° | about 88° |
| Pitch +0.030 | 0.5 / 1.3 / 1.4 / 1.3° | about 45° |
| Pitch -0.030 | -0.5 / -1.4 / -1.5 / -1.6° | about 52° |

Pitch settles in about 2 s, roll in about 6 s.

## Defects found

- **The trim is added to every write** and differs by flight: here pitch -0.097, roll -0.272 (constant through
  all three takes), against -0.046 and -0.008 in the third measuring flight. The argument reaches a new write
  in about 0.3 s, so the first two or three samples show the offset.
- **The trim learner never ran in the Mi-8** (`bias_*` stayed 0). Both seats read the same arguments, so
  `active_read_seat` always sees a cross-fade and returns no seat; the player's seat is not tracked either
  because `run_ai_pilot_wheel` runs only with `ai_pilot_wheel` equipment. The law therefore also took its own
  command for the measured stick position. In the first take it flew with a 0.27 roll offset it could not see.
- The bench did not have the 0.15 to 0.2 s response delay the third measuring flight had found.
