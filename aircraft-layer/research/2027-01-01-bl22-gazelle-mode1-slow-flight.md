# Gazelle Mode 1: slow flight and hover by Petrovich (BL-22 stage 3)

DCS World video game add-on; simulated SA342M, no real hardware. Flown 2027-01-01 at `5b007a93b`,
same mission and load as the [first flight](2027-01-01-bl22-gazelle-mode1-first-flight.md), calm air,
527 m AGL, 542 s with the PA off. Raw data: root checkout,
`docs/acceptance/logs-2027-01-01/gazelle-slow-flight/` (git-ignored).

## How it flew

80, 60, 40, 20 km/h and the hover, each held 20 s, with nudges at all but the hover. No guard trip, no
torque lamp; torque at most 89 %, rotor 98.8 to 100.2 %. He flew steadily until the mission ended.

- **Holds:** height within 0.2 m once settled; in the hover 0.1 m and under 1 km/h.
- **Hover turn:** 30° left in about 6 s at up to 8 °/s, height unchanged.
- **Hover to 100 km/h:** about 50 s, near 2 km/h per second. Too slow (user). The nose stayed at about
  -4° while torque fell from 88 % at 12 km/h to about 60 % from 60 km/h: the power was not used.

## Trim (means over each 20 s hold, arguments)

| Speed km/h | Pitch | Roll | Pedals | Collective | Nose ° | Bank ° | Torque % |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 80 | 0.06 | -0.07 | 0.23 | 0.40 | -0.8 | 0.1 | 54 |
| 60 | 0.09 | -0.03 | 0.37 | 0.43 | -0.3 | 1.8 | 57 |
| 40 | 0.13 | 0.03 | 0.51 | 0.49 | -0.6 | 2.7 | 64 |
| 20 | 0.01 | -0.03 | 0.55 | 0.67 | -0.8 | 3.6 | 80 |
| 0 | -0.11 | -0.10 | 0.49 | 0.75 | 0.3 | 3.3 | 86 |

The hover leaves 7.5 % torque below his line at 93.5 %. It hangs right side low.

## Effect of each control (nudges of 0.05, both ways)

Mean over the first 0.50 s (pitch), 0.30 (roll) and 0.15 (pedals), damping not removed, so these read
**low**. The pitch column compares with the first flight's onset readings, not with its fit.

| Speed km/h | Pitch, deg/s² per 1.0 | Roll | Pedals |
| --- | --- | --- | --- |
| 80 | 85 to 99 | 296 to 350 | 60 to 70 |
| 60 | 67 to 103 | 289 to 381 | 74 to 124 |
| 40 | 116 to 199 | 335 to 352 | 85 to 144 |
| 20 | 102 to 165 | 305 to 332 | 113 to 134 |

## Still to measure

Right hover turn, height changes in the hover, wind, 30° of bank, brisk speed changes, the climb up to
the torque line, the lighter and heavier loads.
