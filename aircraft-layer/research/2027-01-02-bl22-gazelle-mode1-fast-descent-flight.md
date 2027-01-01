# Gazelle Mode 1: fast descent, 30° turns and level flight to 230 km/h, flown (BL-22 stage 3)

DCS World video game add-on; simulated SA342M, no real hardware. Flown 2027-01-02, flight code of
`497622668`, calm air, over open sea, 200 to 500 m, about 970 s with the PA off. Raw data: root checkout,
`docs/acceptance/logs-2027-01-02/gazelle-fast-descent/` (git-ignored). No torque lamp, no hand-back.

## Descent, and "speed 0" on the way down

| Rate, from | Sink held | Collective held / lowest | Torque | Rotor max | Near 10 km/h after the order | Sink at 50 km/h | Nose up |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 7.5, 100 km/h | 7.5 m/s | 0.18 / 0.107 | 35 % | 100.1 % | about 15 s | 1.6 m/s | 15.7° |
| 7.5, 150 | 7.4 | 0.19 / 0.103 | 35 % | 100.1 % | about 18 s | 1.9 | 16.9° |
| 10, 100 | 10.0 | 0.12 / 0.058 | 30 % | 100.1 % | about 19 s | 1.6 | 13.9° |
| 10, 150 | 10.0 | 0.13 / 0.056 | 30 % | 100.1 % | about 18 s | 1.8 | 16.4° |

- His limit at 50 km/h is 3.0 m/s. Under it the sink stays at or below 2.0 m/s.
- The rotor falls in the descent (98.5 to 98.8 %); its maximum comes in the hover.
- The lowest collective comes while the sink builds up and, from 150, in the flare.
- 500 to 200 m at 7.5: level-off without going below 200 m.
- Both rates pass the plan's criterion (collective at least 0.05, rotor under 101 %). Wind is unflown.

## Turns with 30° of bank, 400 m

| 90° turn | Within 3° after | Overshoot | Height | Torque max | Pedals |
| --- | --- | --- | --- | --- | --- |
| Right at 100 km/h | 10.8 s | 1.4° | 399.8 to 400.2 m | 59 % | 0.07 to 0.24 |
| Left at 100 km/h | 10.7 s | 2.3° | 399.6 to 400.2 m | 60 % | -0.02 to 0.13 |
| Left, 3 s into a stop from 150 | 7.4 s | 1.5° | 397.8 to 401.4 m | 88 % | -0.08 to 0.55 |

The bench is pessimistic here (5.6° and 10° of overshoot, 75 % of torque). Turns at 15 m were not flown: the
user ended the tests (*"This is good, further tests not needed"*).

## Level flight by the player, PA on, 400 to 590 m

Means over 8 s, speed within 5 km/h, climb within 1 m/s:

| km/h | Torque | Collective | Pitch stick (+ forward) | Roll stick | Pedals | Nose |
| --- | --- | --- | --- | --- | --- | --- |
| 174 | 64.5 % | 0.56 | 0.22 | -0.12 | -0.04 | -4.6° |
| 180 | 66.2 % | 0.58 | 0.24 | -0.13 | -0.01 | -5.2° |
| 217 | 85.8 % | 0.82 | 0.41 | -0.12 | 0.01 | -6.2° |
| 220 | 84.0 % | 0.80 | 0.41 | -0.11 | 0.00 | -6.2° |
| 228 | 94.2 % | 0.91 | 0.44 | -0.11 | 0.11 | -6.8° |
| 229 | 93.0 % | 0.91 | 0.45 | -0.12 | 0.03 | -6.7° |

- 139 s over 190 km/h, 234 at most. Power ends the level speed at about 230.
- No sign of blade stall up to there: no uncommanded roll or nose-up, pitch stick at most 0.48. The PA may
  hide small ones; the player reported none, and was not asked again.
- The 190 km/h stall line of the law is therefore far too low.
