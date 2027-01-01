# BL-22 stage 3: implementation

DCS World video game add-on. **Role:** implementer. **Base:** `7362e7ffc`.

## Coverage

| ID | State |
|---|---|
| U1, U2, U3, U4, U5, U6, U8 | Built; one profile, `PROFILES["SA342"]`, for the three variants |
| U7 | Open: asked at merge |
| U9, U10, U11, U12, U13, U14 | Built as the plan's defaults |
| U15 | Built: the ground holds him down to 70 km/h |
| U16 | Deferred: the Mi-8's own roadmap entry |
| U17 | Accepted limit, below |
| U18 | Built: 7.5 m/s, up to 10 settable in flight |
| F1 | Ignored (user) |
| R1, R2, R3 | Fixed, within the limits below |

## Departures from the plan

- `tq_zero_pct` 93.5, `k_tq` 0.03, `lead_speed_mps` 4.0.

## Rising ground (not flown; lowest clearance, m: before/now, worst cell)

| "Speed 100" over | from 15 m | from 50 m |
|---|---|---|
| 20 % from 60 m | -6.7/14.2 | 26.5/47.4 |
| 20 % from 20 m | -4.9/**11.8** | 23.1/**43.9** |
| 35 % from 60 m | -63/14.8 | -31/49.8 |
| 20 % to a 30 m ridge | -6.0/7.4 | 28.6/41.7 |
| 30 % to a 45 m ridge | -7.1/7.3 | 25.9/40.7 |

Bold: strict xfails. Hover at 92 %, 35 % slope: 7.2 m.

**Accepted limits** (strict xfails):

- **Hover at 93 % (U17):** 20 % leaves 4.2 m, 30 % reaches him (-5.1 m), and 10 % from
  10 to 35 m (R4). Over 92.5 % no start toward rising ground within 300 m.
- 30 m ridge at 92 %: 5.1 m.

## Values after the fourth flight (not flown, except the slowing)

Slowing 3.0 m/s². Turn bank 30°, the flight tool trips at 38°.

**"Speed 0" in a descent** (worst bench case):

| Rate | Sink at 50 km/h | Over his slow limits | Stop, from 100 / 150 |
|---|---|---|---|
| 5, before | 4.2 | 1.3 | 15.3 / 19.9 s |
| 7.5 | 2.0 | 0.2 | 18.7 / 22.7 s |
| 10 | 2.1 | 0.2 | 25.6 / 24.1 s |

- Each rule alone fails tests.
- Level stops, also with 1 m/s gusts: unchanged to 0.1 s.
- At 10, 8 m/s headwind: 1.3 over, no hand-back.
- Lowest collective: 0.10 at 7.5, 0.02 at 10; on its stop on the pessimistic plant.
- Flight tool: 0.8 m/s below its sink trip.

**Turns.** 90° at 100 / 150 km/h: torque 75 / 76 %, overshoot up to 5.7°. A break flies as an
ordinary turn.

## Checks

- **Identity** against `36cb334dc`: 1206 shared tests, **0 differing**.
- Flight control set 1318 passed; bench and debug API 430, 14 xfails; body-layer flight tests 400.
- Full suites: outstanding (user).

## Limits

- **A hover needing over 93.5 % torque** ignores a speed order.
- **Rotor speed in a flare is not modelled.**
