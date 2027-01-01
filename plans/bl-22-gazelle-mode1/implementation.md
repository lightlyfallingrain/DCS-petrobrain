# BL-22 stage 3: implementation

DCS World video game add-on. **Role:** implementer. **Base:** stage 1 `e5a32c77c`,
stage 2 `8d561f3cf`, flight corrections `feb07f7c3`, start out of the hover `5c52992ee`.

## Coverage

| ID | State |
|---|---|
| U1 SA342M first | Values from its probe flight |
| U2 PA off at the take, on at handback | Built, switch mapped |
| U3 torque to the lamp | Line at 93.5 % on the gauge; lamp as backstop |
| U4 cautious first profile | Shipped as `PROFILES["SA342"]` |
| U5 order | Kept |
| U6 one model for three variants | All three names get this profile and these limits |
| U7 | Open: asked at merge |
| U8 PA on at every hand-back | Built, flown |
| U9, U10 | Plan's defaults: -10° is a target; no height rule |
| R1 to R4, stuck PA | Fixed |

F1 (release and take in one frame): not possible in play, ignored by user decision.

## Values that differ from the plan

- `tq_zero_pct` 93.5, `k_tq` 0.03: margin for a gauge 1 % low.
- **`lead_speed_mps` 4.0, not the carried 3.0.** At 3.0 the plan waits for him and the nose stops at
  -14.7°, short of the user's -15 to -20.

## Bench (`test_sa342_bench_lua.py`, flown trims and torque, cells 0.7 to 1.5): worst

| Hover to 100 | 97 km/h after | Nose at 10 / 25 / 45 / 60 km/h | Torque % | Height m | Pedal |
|---|---|---|---|---|---|
| Before | 51 s | -3 / -3 / -4 / -4 | 88.6 | 1.1 | 0.57 |
| Hover at 87.5 % | 16 s | -10 / -10 / -15 / -18 | 91.8 | 2.2 | 0.58 |
| at 93 % | 21 to 35 s | 0 / -11 / -16 / -17 | 93.5 | 2.5 | 0.58 |
| In a right hover turn | 20 s | -10 / -10 / -16 / -17 | 91.6 | 2.2 | 0.75 |

- Overshoot 0.6 km/h (2.1 out of a turn); lamp dark.
- **"Speed 0" at 47 km/h: he still reaches 87 km/h**, 2.8 m up.
- 100 to 150 km/h: 16 s (was 21), nose -11° (was -6). Unchanged: from 120 km/h, holds, turns, slowing,
  climbs.
- No hunting: short of torque the nose comes up, then goes on.

## Checks

- **Identity** against `8ca694946`: 1206 shared tests, 1,244,668 writes, 1,398,403 law outputs,
  **0 differing**.
- Flight control set: 1318 passed; bench 170.
- **Full suites are outstanding by user decision** until the flight model is finished.

## Limits

- **A hover that needs more than 93.5 % torque** ignores a speed order.
- The pedal stop is unread.
- 179 of 200 locals in `flight_control.lua`.
