# 2026-12-30: Mi-8 Mode 1 debug flights (DCS World video game add-on, BL-21)

Branch `feature/bl-21-mi8-mode1`, Mi-8 instant action, about 510 to 660 m AGL, 117 to 178 km/h, SAU
pitch and roll on. Raw data: `logs-2026-12-30/mi8-mode1-second-flight/` (not committed; each
mission starts where the time falls back to 0).

## The user's words

> good behaviour. 30 deg turn a bit fast. Mi-8 could aim for 20-25 degree bank in normal turns

On the continuous cyclic law with the 22° bank aim, choosing it for the Mi-8:

> yes, the last two flight behaved very well

On what Petrovich should do in the Mi-8:

> Should press trim when desired attitude is established. That does cause a small jerk, but that
> allows SAU to stabilize to that bank and pitch.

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

## Third mission: a take with the stick far off

At 93 s, 109 km/h, every write landed 0.80 aft and 0.48 right of the command. The nose rose to 26°;
the watch handed back after 3 s. The user: "DCS bug, restarting DCS"; it was gone afterwards. The trim
fit gave -0.356 for both axes: the stick moves at a limited rate over such a distance, the fit assumes
an exponential settle. **Open:** refuse the take or hand back at once.

## Fourth mission: 30° turns, bank aim 22°, about 170 km/h

| Cyclic law | Most bank, right / left | Past the heading | Within 2° after |
| --- | --- | --- | --- |
| Move and hold | 30° / 28° | 2.4° / 1.4° | 11.5 s / 7 s |
| Move and hold, heading lead 2.0 s | 27° / 26° | 2.9° / 0.4° | 13.5 s / 8.5 s |
| Continuous (`cyclic_hold` 0) | 23.5° / 23.5° | 0.1° / 0° | 7.5 s / 7.5 s |

## Fifth mission: continuous law from the take, bank aim 22°

| Mission time | What | Result |
| --- | --- | --- |
| 75 to 96 s | Take and hold, 165 km/h | Bank 5° at first, within 0.2° from 86 s |
| 102 to 126 s | 165 to 120 km/h | 8.6 s, height within 6 m |
| 127 to 170 s | 30° right and left, 120 km/h | Bank 22° / 23°, 0.6° / 0.4° past, within 2° after 5.5 / 9.6 s |
| 178 to 202 s | 120 to 170 km/h | 8.5 s, nose 11° down, rotor at least 93 % |
| 204 to 236 s | 50 m up | Up to 7.4 m/s, 1.4 m past |
| 272 to 301 s | 50 m down | Up to 6.3 m/s, 0.4 m past |
| 302 to 336 s | 90° turn, 167 km/h | Bank 22 to 23.5°, 0.1° past, within 2° after 21 s |

## Read from the trace

- The circling of the first flight did not return with either cyclic law: the stick-reading and trim
  faults fixed since are the likely cause. The later missions
  decided for the continuous law.
- Bank settles over 2 to 3 s after a stick movement, longer than the bench assumes, and to about
  90 to 105° per 1.0 of stick (`cyclic_hold_table_r` has 76 to 79).
- One gap of about 3 s in the collector's answers; no effect on the flight.
