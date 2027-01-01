# Gazelle Mode 1: the brisk start and the stop order, flown (BL-22 stage 3)

DCS World video game add-on; simulated SA342M, no real hardware. Flown 2027-01-01 at `93d208b5f`, same
mission and calm air as the [slow flight](2027-01-01-bl22-gazelle-mode1-slow-flight.md), 448 to 500 m
AGL, about 915 s with the PA off. Raw data: root checkout,
`docs/acceptance/logs-2027-01-01/gazelle-brisk-start/` (git-ignored). No flight limit trip, no torque lamp.

## Start out of the hover to 100 km/h

Times from the first row of each test, which includes 2 to 3 s before the order acts.

| Case | 25 / 50 / 75 / 95 km/h after s | Nose | Torque max | Pedal max | Height |
| --- | --- | --- | --- | --- | --- |
| `run_out_accel_mps2` 2.2 | 5.6 / 9.0 / 11.8 / 15.1 | -15.3° | 93.4 % | 0.62 | 447.5 to 449.8 m |
| 3.0 (shipped) | 8.3 / 11.5 / 14.0 / 17.2 | -17.4° | 93.1 % | 0.63 | 447.2 to 449.7 m |
| 3.0 in a right hover turn of 100° | 10.6 / 14.2 / 16.9 / 20.3 | -16.8° | 93.5 % | 0.81 | 447.2 to 449.7 m |
| Hover to 40 km/h | settled without overshoot | -10.9° | 93.0 % | 0.59 | 499.5 to 501.0 m |

- Full right pedal reads argument 266 = **1.0** on the ground.
- Rotor lowest 98.2 %. The torque peak comes at 12 to 13 km/h, the second one (about 92 %) at 70 km/h.
- Torque and nose dip once at 15 to 25 km/h (nose -10.4 to -8.2 and back down).

## Start during a climb: he gets stuck

"Altitude 500" from the hover at 448 m, 2 s later "speed 100": the nose goes to -8°, then back to -1°.
For 15 s he climbs at 2.0 m/s at 14 to 17 km/h with torque at 93 %, and the plan's clock waits
(`ol_wait_spd` 0.02 to 0.15). Only within 15 m of the height does he accelerate, then normally. The climb
takes the torque that the speed needs.

## A new order during the start (as built, before stage 6)

| Order | Acts at | Peak | Time to peak | Nose at the order, lowest | Height gain |
| --- | --- | --- | --- | --- | --- |
| "speed 0" | 51 km/h | 89 km/h | 5.4 s | -16°, -17.3° | 2.6 m |
| "speed 60" | 53 km/h | 89 km/h | 5.1 s | -17°, -17.9° | 2.5 m |
| "speed 0" | 87 km/h | 97 km/h | 2.9 s | -12° | 2.5 m |

- He trails the plan by 11 to 13 km/h in the run; the clock waits lightly (0.82 to 0.91).
- The nose rises at about 5 °/s, to +9° after the peak. Torque falls from 91 to 42 %, rotor at least 98.2 %.
- After the peak at 89 he is at 60 km/h 6 s later and ends on 60 without undershoot.

## Firmer speed changes (`one_law.speed_accel_cap_mps2` 2.4 live, shipped 0.8)

- **100 to 150:** about 10 s, nose -13.5°, torque 88 %, height -3 m. At 150 small torque waves (50 to 59 %).
- **150 to the hover:** nose up to **+11.2°** after 7 s; 97 km/h after 10 s, 51 after 18 s. Height within
  2.5 m, torque lowest 30 %, rotor 98.7 to 100.1 %, collective lowest 0.14.
- **Under 50 km/h it fades:** nose 2 to 4°, another 20 s to the hover. Under 80 km/h the bound blends
  toward the top-level `speed_accel_cap_mps2`, which is not live.
- At the shipped 0.8 the nose stays at 1 to 2° and 100 km/h to the hover takes about 60 s.

The user: *"Slowing down should use higher pitch angles, similar to acceleration but up."*

## Hand-back at 100 km/h

PA on in the same row, bank at most 9°. The pedals jumped from Petrovich's 0.12 to -0.15 and the heading
swung 20° left in 1.5 s, then the aircraft drifted up at 1.5 m/s and slowed on the PA. The player's own axes stood elsewhere: acceptable (user).

## Flight tool

Three reads of `/debug/trace` hung with no gap in the recording, two of them for the tool's whole 5 s,
which ended a watch and left the guard blind meanwhile. The tool now tries again after 0.5 s.
