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
| R1, R2, R3 | Fixed, within the limits below |

F1 (release and take in one frame): ignored by user decision.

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

## Values after the fourth flight

| | Was | Now |
|---|---|---|
| `slow_run_accel_mps2` | 2.4 | 3.0 (user; flown) |
| Turn bank | 20° | 30°; flight tool trips at 38° |
| `routine_descent_rate_mps` | 5.0 | **5.0: the doubling is deferred** |

**Descent.** At 10 m/s, level-offs and rising ground are clean. "Speed 0" in the descent hands the
controls back: sink at 50 km/h 8.3 m/s (his own limit 3.0), 3.9 at today's rate. First hand-back at 6.
The sink is bounded by the present speed only and recovers at 1 m/s² while the speed falls at 3: for
the architect. The collective also reaches its stop, from 150 km/h already
at 5.5 m/s.

**Turns.** 90° at 100 / 150 km/h: torque 75 / 76 % (63 / 66), height within 1.2 m, overshoot up to
5.7° (2.7). At 60 km/h the bank stays under 6°. `break_max_bank_deg` is 30 too: a break flies as an
ordinary turn.

## Checks

- **Identity** against `6162199cc`: 1206 shared tests, **0 differing**.
- Flight control set 1318 passed; bench and debug API 354, 18 xfails; body-layer flight tests 400.
- Full suites: outstanding (user).

## Limits

- **A hover needing over 93.5 % torque** ignores a speed order.
- **Rotor speed in a flare is not modelled.**
