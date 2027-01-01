# BL-22 stage 3: implementation

DCS World video game add-on. **Role:** implementer. **Base:** `145dee26f`.

## Coverage

| ID | State |
|---|---|
| U1 to U6, U8, R1 to R4 | Built; one profile, `PROFILES["SA342"]`, for the three variants |
| U7 | Open: asked at merge |
| U9, U10, U11, U12, U13, U14 | Built as the plan's defaults |
| Plan 1, 2, 3 | Built, with the planned values |

F1 (release and take in one frame): ignored by user decision.

## Departures from the plan

- `tq_zero_pct` 93.5, `k_tq` 0.03, `lead_speed_mps` 4.0 (at 3.0 the nose stops at -14.7°).
- **(2)** The plan enters the new direction with its ordinary jerk: else a stop at 29 km/h ran 11 km/h
  backward. Gaps under 0.5 m/s are left alone: holds unchanged.
- **(3)** Only climb beyond the ground's own counts: else 1.4 m of clearance was lost at 10 m.

## Bench (`test_sa342_bench_lua.py`, plant fitted to the flown trace, cells 0.7 to 1.5): worst

| Case | Time | Nose | Height | Lowest collective |
|---|---|---|---|---|
| 150 to hover | 21.9 s | +13.8° | **-3.2 m** | 19 % |
| 100 | 16.4 s | +14.4° | -2.8 m | 28 % |
| 50 | 11.3 s | +13.3° | -2.0 m | 44 % |
| "Speed 0" at 50 in the start | **peak 82 km/h, 4.4 s** | 6.0 °/s | +2.9 m | 32 % |
| Climb, then speed: 60 km/h | 10.8 s (was 12.4) | -16.6° | climbs on | |
| the same, hover at 92 % | **18.9 s** (was 35.6) | -15.8° | climbs on | |

- Bold misses the plan; strict xfails: height at cell 1.5, 60 km/h at 92 % (speed alone: 12.8 s).
- **Run 3.0 / 3.5 from 150:** nose 17.2 / 18.3°, collective 17 / 16 %, torque at the end 87.5 %. 3.5 gains
  only 0.5 s. The collective reaches its stop only in a hover needing 70 %.
- A reversal, turn or height change during it: lamp dark, never beyond -2 km/h.
- Start, turns, holds, climbs: unchanged.

## Checks

- **Identity** against `5056224c4`, every mechanism commit: 1206 shared tests, **0 differing**.
- Flight control set: 1318 passed; bench and debug API 266, 7 xfails; body-layer flight tests 365.
- Full suites: outstanding by user decision.

## Limits

- **A hover that needs more than 93.5 % torque** ignores a speed order.
- **Rotor speed in a flare is not modelled:** the bench cannot clear 3.0 or 3.5 for overspeed.
- "Move back" 10 km/h from the hover is brisker: nose 3.9° (was 2.7°).
- Accelerating from a low hover over ground rising 20 % ahead, he hits it: since the brisk start (R2).
