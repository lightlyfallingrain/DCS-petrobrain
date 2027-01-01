# BL-22 stage 3: implementation

DCS World video game add-on. **Role:** implementer. **Base:** stage 1 `e5a32c77c`,
stage 2 `8d561f3cf`, flight corrections `feb07f7c3`.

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
| R1 to R4, stuck PA | Fixed |

F1 (release and take in one frame): not possible in play, ignored by user decision.

## Values that differ from the plan

- `tq_zero_pct` 93.5, not 94; `k_tq` 0.03, not 0.04: a gauge 1 % low would reach the lamp.
- Pitch 123, 108, 73 deg/s² per 1.0 at 100, 120, 150 km/h (was 155), from the first flight.
- `k_dv_table` 0.004 to 0.0023 pedal per km/h (was the Mi-24P's 0.0018 to 0.0004), from the flown
  trims.

## Bench (`test_sa342_bench_lua.py`, cells at 0.7, 1, 1.5): worst

| 100 and 150 km/h | |
|---|---|
| Hold after a 4° bank, 3° nose knock | still; 0.1 m |
| 30° heading | 8.8 s to 2°, bank 22.5° |
| ±50 m | 14.2 s to 5 m, 5.2 m/s, torque 91 % |
| ±30 km/h | 15.0 s to 3 km/h, nose -9.3° |

| Slow, calm | Pedal left | Torque % | Nose ° |
|---|---|---|---|
| to 60 | 0.61 | 61 | 3.1 |
| to 40 | 0.43 | 68 | 3.5 |
| to 20 | 0.43 | 78 | 3.7 |
| to 0 | 0.43 | 83 | 3.4 |
| Hover, 30° left / right | 0.39 / 0.19 | 83 | 0 |
| Back to 100 from each | 0.43 | 83 | 4.2 |

Sink at most 0.11 m/s, bank 0.5° (6° in 5 m/s of crosswind). No value changed for slow flight.

## Checks

- **Identity** against `e5a32c77c`, Mi-24P and Mi-8: 1119 shared tests, 1,243,464
  writes, 1,396,058 law outputs, **0 differing**.
- Flight control set: 1318 passed; bench 113. ruff and `luac5.1 -p` clean.
- **Full suites are outstanding by user decision** until the flight model is finished.

## Limits

- Under 100 km/h the plant uses the probe's rough trims; under 15 km/h guesses.
- **A hover that needs more than 93.5 % torque** sinks slowly and ignores a speed order.
  A lower height order frees it if the excess is small.
- Slow flight runs on the Mi-24P's hover and yaw values.
- 179 of 200 locals in `flight_control.lua`.
