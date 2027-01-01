# BL-22 stage 3: implementation

DCS World video game add-on. **Role:** implementer. **Base:** `b5ce00871`.

## Coverage

| ID | State |
|---|---|
| U1, U2, U3, U4, U5, U6, U8 | Built; one profile, `PROFILES["SA342"]`, for the three variants |
| U7 | Open: asked at merge |
| U9, U10, U11, U12, U13, U14 | Built as the plan's defaults |
| U15 | Built: the ground holds him down to 70 km/h |
| U16 | Deferred: the Mi-8's own roadmap entry |
| R1, R2, R3 | Fixed; R2 misses below |

F1 (release and take in one frame): ignored by user decision.

## Departures from the plan

- `tq_zero_pct` 93.5, `k_tq` 0.03, `lead_speed_mps` 4.0 (at 3.0 the nose stops at -14.7°).
- A new speed order enters its direction with the ordinary jerk; gaps under 0.5 m/s are left alone.
- R3's bench case runs at 120 km/h too: at 70 nothing shows.
- `slow_end_accel_mps2` acts only under about 1.2: its test catches 0.5, not 1.0.

## Rising ground (lowest clearance, m: before/without the start/now, worst cell)

| "Speed 100" over | from 15 m | from 50 m |
|---|---|---|
| 20 % from 60 m | -6.7/8.8/14.8 | 26.5/39.2/47.4 |
| 20 % from 20 m | -4.9/14.9/11.9 | 23.1/41.7/45.2 |
| 20 % from 150 m | 1.3/9.3/14.8 | 34.8/42.7/49.8 |
| 10 % from 60 m | 7.8/12.5/14.8 | 41.6/43.6/49.8 |
| 35 % from 60 m | -63/-27/14.8 | -31/-0.3/49.8 |
| 20 % to a 30 m ridge | -6.0/7.3/8.0 | 28.6/39.2/41.7 |
| 30 % to a 45 m ridge | -7.1/4.6/7.3 | 25.9/38.9/40.7 |

Level start over flat ground: same to 0.1.

**Misses, hover at 92 %** (strict xfails):

- **30 and 35 %: he hangs at 13 km/h and the ground reaches him** (-15, -33 m). Before: -46, -117.
- 30 m ridge: 5.9 m; 7.5 without the start.
- Look-ahead 8 clears them by 14.7 and 9.8, but leaves the ridge 6.0 m at normal torque.

**Costs:** climbing from 15 m over flat ground, 60 km/h comes 0.3 to 2.2 s later, 4.2 s at 92 %;
climbing toward a ridge at 92 %, 100 s (was 22).

## Slowing, turn-round, speed before climb (worst cell)

- 150/100/50 to the hover: 21.9/16.4/11.3 s, nose up to +14.4°, height -3.2 m (xfail over 3).
- "Speed 0" at 50 in the start: peak 82 km/h. Climb, then speed: 60 km/h in 10.8 s, 18.9 at 92 %
  (xfail over 12).

## Checks

- **Identity** against `2c54713fd`, every commit: 1206 shared tests, **0 differing**.
- Flight control set 1318 passed; bench and debug API 329, 10 xfails; body-layer flight tests 367.
- Full suites: outstanding by user decision.

## Limits

- **A hover that needs more than 93.5 % torque** ignores a speed order.
- **Rotor speed in a flare is not modelled.**
- "Move back" 10 km/h from the hover: nose 3.9° (was 2.7°).
