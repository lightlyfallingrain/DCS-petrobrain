# Gazelle Mode 1: firm slowing and low flight, flown (BL-22 stage 3)

DCS World video game add-on; simulated SA342M, no real hardware. Flown 2027-01-01 at `d3868701c`, calm air,
over open sea, 500 to 580 m, then 50 m and 15 m, about 980 s with the PA off. Raw data: root checkout,
`docs/acceptance/logs-2027-01-01/gazelle-firm-slowing/` (git-ignored). No torque lamp.

## Slowing to the hover

Times from the order acting to 5 km/h. "Under" is the lowest point against the ordered height.

| From | Height | `slow_run_accel_mps2` | Time | Nose up | Under | Torque max | Collective min |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 150 | 500 m | 2.4 | 21.5 s | 14.5° | 2.7 m | 93.1 % | 0.13 |
| 150 | 500 m | 2.4 | 21.6 s | 14.2° | 2.5 m | 91.7 % | 0.13 |
| 150 | 550 m | 3.0 | 19.8 s | 16.2° | 2.8 m | 91.6 % | 0.12 |
| 100 | 500 m | 2.4 | 15.9 s | 14.4° | 2.3 m | 92.1 % | 0.21 |
| 100 | 50 m | 3.0 | 14.9 s | 17.5° | 2.0 m | 86.4 % | 0.18 |
| 100 | 15 m | 3.0 | 15.8 s | 17.5° | 0.9 m | 90.3 % | 0.18 |
| 50 | 580 m | 3.0 | 10.7 s | 12.9° | 1.8 m | 91.9 % | 0.36 |

- Rotor 98.6 to 100.3 %. He sinks at 10 to 30 km/h, where the lift must come back; the lowest point comes
  at 3 to 17 km/h.
- At 15 m the collective comes in harder at 17 km/h (0.59 to 0.78) and stops the sinking sooner.
- The settled hover takes 86 % torque at 500 m, 81 % at 50 m, 80 % at 15 m.
- The bench (150 km/h: 21.9 s, +13.8° at 2.4; 19.6 s, 17.2° at 3.0) agrees.

The user chose the firmer slowing: *"use firmer"*.

## Start to 100 km/h, low

| Height | 50 / 75 / 98 km/h after s | Nose | Torque max | Lowest point |
| --- | --- | --- | --- | --- |
| 50 m | 11.1 / 13.4 / 17.6 | -17.9° | 90.7 % | 49.2 m |
| 15 m | 11.1 / 13.5 / 17.6 | -17.8° | 90.2 % | 14.3 m |

After it he rises up to 1.7 m over the height and the heading swings 6° right at 90 to 100 km/h, then back.

## Orders during a start, climb with speed

- "speed 0" at about 48 km/h: peak 82 (89 before); "speed 60": peak 83 (89), steady on 60 about 12 s later.
- From the hover "climb 50 m", then "speed 100": 50 km/h after 15.7 s, 98 after 24.3 s, height after about
  33 s. Torque over 93.5 % for 0.7 s, 93.65 % at most. He no longer hangs at 15 km/h.
- From the hover "speed 50", then "climb 30 m": both reached after about 26 s.

## Descent at 100 km/h

Steady 5.0 m/s (`routine_descent_rate_mps` 5), no undershoot at 150 or 50 m; 15 m reached at 14.9 m lowest.
Means at 95 to 105 km/h:

| Vertical speed, m/s | -5 | -3 | -2 | 0 | +5 |
| --- | --- | --- | --- | --- | --- |
| Collective | 0.24 | 0.29 | 0.32 | 0.38 | 0.57 |
| Torque, % | 39 | 43 | 46 | 51 | 67 |

The user: *"Descend rate could be doubled"*. Extrapolated, 10 m/s needs about 0.1 of collective at 100 km/h;
unflown.

## Hand-back at 100 km/h

PA on in the same row, bank at most 8.5°.
