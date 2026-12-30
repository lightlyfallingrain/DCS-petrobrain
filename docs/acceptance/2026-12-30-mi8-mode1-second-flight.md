# 2026-12-30: second Mi-8 Mode 1 debug flight (DCS World video game add-on, BL-21)

Branch `feature/bl-21-mi8-mode1`, Mi-8 instant action, about 550 to 640 m AGL, 126 to 178 km/h, SAU
pitch and roll on. Raw data: `logs-2026-12-30/mi8-mode1-second-flight/` (not committed; the second
mission starts where the time falls back to 0).

## The user's words

> good behaviour. 30 deg turn a bit fast. Mi-8 could aim for 20-25 degree bank in normal turns

Earlier, on pace: "it takes ~8s to turn 30 degrees or accelerate/decelerate 50km/h. Normal flying,
not agressive."

## First mission, `532b38121`

| Mission time | What | Result |
| --- | --- | --- |
| 92 to 126 s | Hold | Takeover smooth, no circling, bank within 5° |
| 129 to 160 s | 10° turn | On heading in 5 s, then drifted 5° back |
| 192 s | Handed back by command | Pedals running away: sideslip -5 to +19°, bank to 5° |

Cause: the Mi-8's slip ball reads -0.0144 per degree of sideslip, opposite to the Mi-24P's, and the
law learns its rest sideslip from the ball. Fixed in `b0cfac4e0`.

## Second mission, `b0cfac4e0`

| Mission time | What | Result |
| --- | --- | --- |
| 82 to 142 s | Hold | Bank within 1.6°, ball centred, stick at rest 92 % of the time |
| 146 to 171 s | 10° turn | 4 s, under 1° past the heading |
| 176 to 205 s | 156 to 176 km/h | Within 4 km/h in 5 s |
| 209 to 242 s | 30° turn | 5 s, 33° of bank, 4.7° past the heading, within 2° after 13 s |
| 247 to 280 s | 176 to 126 km/h | 8 s, height within 8 m |
| 286 to 306 s | 126 to 176 km/h | About 10 s to near speed, nose 12° down at most |
| 333 to 348 s | Hold, `cyclic_hold` 0 | Calm, bank within 1.5° |
| 349 to 376 s | 30° turn, `cyclic_hold` 0 | 6 s, 31° of bank, 0.1° past, within 2° after 9 s |

## Read from the trace

- The circling of the first flight did not return with either cyclic law: the stick-reading and trim
  faults fixed since are the likely cause. One turn each does not decide between the laws.
- Bank settles over 2 to 3 s after a stick movement, longer than the bench assumes, and to about
  90 to 105° per 1.0 of stick (`cyclic_hold_table_r` has 76 to 79).
- One gap of about 3 s in the collector's answers; no effect on the flight.
