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

- `tq_zero_pct` 93.5, `k_tq` 0.03, `lead_speed_mps` 4.0 (at 3.0 the nose stops at -14.7°).
- A new speed order enters its direction with the ordinary jerk; gaps under 0.5 m/s are left alone.
- R3's bench case runs at 120 km/h: at 70 nothing shows.
- `slow_end_accel_mps2` only softens, under about 1.2.

## Rising ground (lowest clearance, m: before/slow start/now, worst cell)

| "Speed 100" over | from 15 m | from 50 m |
|---|---|---|
| 20 % from 60 m | -6.7/8.8/14.2 | 26.5/39.2/47.4 |
| 20 % from 20 m | -4.9/14.9/**11.8** | 23.1/41.7/**43.9** |
| 20 % from 150 m | 1.3/9.3/14.8 | 34.8/42.7/49.8 |
| 10 % from 60 m | 7.8/12.5/14.8 | 41.6/43.6/49.8 |
| 35 % from 60 m | -63/-27/14.8 | -31/-0.3/49.8 |
| 20 % to a 30 m ridge | -6.0/7.3/7.4 | 28.6/39.2/41.7 |
| 30 % to a 45 m ridge | -7.1/4.6/7.3 | 25.9/38.9/40.7 |

Flat ground: same to 0.1.

Bold: strict xfails, 3.1 m under the slow start (3 allowed) and under 45 m.

**Hover at 92 %, from 15 m:** 25/30/35 % slope 14.6/14.6/7.2 m, 60 km/h after 20/23/24 s.

**Accepted limits** (strict xfails):

- **Hover at 93 % (U17):** 20 % leaves 4.2 m, 30 % reaches him (-5.1 m), and 10 % from
  10 to 35 m (R4). Over 92.5 % no start toward rising ground within 300 m.
- 30 m ridge at 92 %: 5.1 m, 7.5 without the start.

**Cost:** climbing from 15 m, 60 km/h up to 2.2 s later.

**Seen:** holding 100 km/h up 15 to 20 %, torque ripples by 1.5 %; not new.

## Slowing, turn-round, speed before climb (worst cell)

- 150/100/50 to the hover: 21.9/16.4/11.3 s, nose up to +14.4°, height -3.2 m (xfail over 3).
- "Speed 0" at 50 in the start: peak 82 km/h. Climb, then speed: 60 km/h in 10.8 s, 18.9 at 92 %
  (xfail over 12).

## Checks

- **Identity** against `6162199cc`, every commit: 1206 shared tests, **0 differing**.
- Flight control set 1318 passed; bench and debug API 330, 14 xfails.
- Full suites: outstanding (user).

## Limits

- **A hover needing over 93.5 % torque** ignores a speed order.
- **Rotor speed in a flare is not modelled.**
