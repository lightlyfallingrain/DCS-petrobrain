# BL-B154 card 3 flight: height changes after amendment 6 (2026-12-06)

DCS World video game add-on: the simulated Mi-24P. Flown through the debug API by the main loop; the user in the
cockpit. Code: `feature/bl-b154-one-law` at `34494f00` (root detached there; export version `2026-12-05c`,
confirmed in flight by the new `one_law__lift_per_vs_scale` key being accepted). Mission: over the sea (500 m AGL =
MSL), calm air, SAU off, `MAX_TURN_BANK_DEG` 30. Recorder session `b154-card3` (repo root
`docs/acceptance/logs-2026-12-06/b154-card3/`, git-ignored), one mission, t 0 to about 1490 s. Each goal sent with
`--wait`, then held 45 s. Readings from `aircraft-layer/tools/replay_one_law.py` and the main loop's turn reader.

## The user's words, verbatim

- *"windows up"*
- *"Stop flight"* (hand-back answered "You have controls.")

## Readings

**The off/on pair (1.16 (8) rows 2-3), 200 km/h, 100 m:**

| | `lift_per_vs_scale` 0 (t 52-198 s) | `lift_per_vs_scale` 1 (t 205-350 s) |
|---|---|---|
| 500 -> 600 m: past / back | 3.52 m / 0.46 m | **1.02 m** / 0.26 m |
| 600 -> 500 m: past / back | 3.46 m / 0.57 m | **0.74 m** / 0.49 m |
| achieved / asked up-accel | 0.77 / 0.80 | 0.91 / 0.95 |
| inside 2 m for good | 29.2 s / 28.3 s | **19.1 s / 19.1 s** |
| lift lost per m/s (fit) | 0.50 / 0.48 | 0.51 / 0.53 |

**All other height changes (term on):**

| | past | back | inside 2 m | peak v/s | notes |
|---|---|---|---|---|---|
| 200 km/h, 500 -> 530 m | 0.80 m | 0.17 m | 11.4 s | 3.8 m/s | loss fit 0.67 |
| 200 km/h, 530 -> 500 m | 0.67 m | 0.23 m | 11.3 s | 3.8 m/s | loss fit 0.61 |
| 200 km/h, 500 -> 800 m | 0.71 m | 0.20 m | 44.5 s | 8.4 m/s | |
| 200 km/h, 800 -> 500 m | 0.49 m | 0.45 m | 44.4 s | 8.2 m/s | collective lowest -0.63 |
| 250 km/h, 500 -> 600 m | 1.26 m | 0.08 m | 22.5 s | 6.2 m/s | collective-limited; height clock down to 0.73; a plan drawn for 6.23 m/s: 22.3 s (+0.2 s) |
| 250 km/h, 600 -> 500 m | 1.30 m | 0.19 m | 19.1 s | 8.0 m/s | loss fit 0.81 |
| 250 km/h, 500 -> 530 m | 0.87 m | 0.07 m | 11.6 s | 3.7 m/s | loss fit 0.77 |
| 250 km/h, 530 -> 500 m | 0.90 m | 0.07 m | 11.6 s | 3.8 m/s | loss fit 0.97 |

**Turns (regression check):** 250 km/h, 30 deg each way 0.91 / 1.04 deg past, 90 deg each way 0.81 / 1.26 deg past;
from 10 s after the roll-out within 0.46-0.79 deg. 200 km/h, 90 deg each way 0.19 / 0.07 deg short, within
0.38-0.43 deg. Height in turns 497-504 m.

**Speed changes:** 200 -> 250 km/h 1.50 km/h past, 0.01 back, lowest nose -9.7 deg, one reversal; 250 -> 200 km/h
2.00 km/h past, 0.23 back.

## Verdict against the go (1.16 (6), U79, U81)

- Height: **met** at both speeds, every change inside 2 m past and 1 m back; the lift-loss term is the cause, shown
  by the off/on pair. U81 "not lazy": 100 m at 200 km/h inside 2 m by 19.1 s (go 22 s); the collective-limited
  250 km/h climb +0.2 s on a plan drawn for the rate held (go 3 s).
- Turns and speed changes: unchanged from card 2, met.
- Floor removal: lowest collective -0.64, sink at most 8.2 m/s; no lurch.

## For later (main-loop reading)

- The fitted lift loss at 250 km/h is 0.57-0.97 m/s^2 per m/s, above the 0.5 the table holds at every speed (only
  200 km/h was measured before). The go was met anyway; a later tuning could set the 250 km/h row from this flight.
