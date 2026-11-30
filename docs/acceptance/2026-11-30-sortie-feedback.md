# Sortie feedback — 2026-11-30 (BL-16 re-fly card v3)

Branch flown: `feature/bl16-lift-vector-law` @ `78d9c0cc` (root checkout at the time of the
logs; card https://claude.ai/artifact/Gr5e3whH5tefWkWiyvqaQ6, source
`docs/acceptance/2026-11-30-bl16-refly-card.md`).

Logs (gitignored, kept locally): `docs/acceptance/logs-2026-11-30/s6-aircraft_layer_debug.log`,
`s6-aircraft_layer_flight_trace.log` (one flight, sim t = 0–246.6 s).

## Sortie 6 — user's words, verbatim

> Break turns: still significant pitch wobble

## Reading (main loop, before exploring — a reading, not a diagnosis)

Four turns in the log, all mode 1, two takes (t=16.9, t=65.8) with one hand-back between
(t=55.8). Each SAU button was pressed and released once per take/hand-back (debug log, device
10 press/release pairs) — consistent with A1, though the user did not report on A1.

| turn | start | ground speed | bank peak | pitch range | pitch error (pitch − `theta_d`) | collective `u_c` | sink |
|---|---|---|---|---|---|---|---|
| left | t=87.8 | 143 km/h | 52° | −10.7 … +3.8 | −6.4 … +5.5 | −0.10 … 0.45 | −4.8 |
| right | t=111.8 | 140 km/h | 56° | −5.3 … +11.2 | −7.2 … +10.4 | −0.07 … 0.53 | −7.6 |
| right break | t=166 | 224 km/h | 57° | −14.8 … +10.3 | −12.9 … +13.9 | −0.23 … 0.55 | −9.9 |
| left break | t=228 | 227 km/h | 52° | −7.2 … −0.1 | −4.3 … +3.8 | −0.37 … 0.47 | −8.4 |

**The BL-B146 gate split did not fix it.** The right break at 224 km/h rings with pitch ±13°,
period ~4.5 s, three or more cycles, and keeps ringing after the roll-out at bank < 8°
(t=179–185, pitch −12 → +4 → −7). The sortie-4 break before the fix was ±10° at 189 km/h.
`theta_i` (the pitch trim) only drifts 0.16 → 0.08 through the whole break, so the integrator
freeze was not what drove the wobble. The 2026-11-30 root cause in `BL-B146.md` was wrong or
at best minor.

**What moves together, right break** (trace, t=166–185):

- Collective `u_c` swings 0 ↔ 0.5 with the same ~4.5 s period, **in phase with the sink**
  (`u_c` peaks 0.43 / 0.47 at the sink peaks −9.1 / −9.8 m/s).
- Pitch follows collective about 1.4 s later: collective up → nose up; collective down → nose
  down (`u_c` 0.43 at t=170.1 → pitch +8.5 at 171.4; `u_c` 0.01 at 172.4 → pitch −14.6 at
  173.9).
- At 224 km/h (62 m/s) each degree of pitch is ~1 m/s of vertical speed, so the pitch swing
  itself makes the sink swing.
- Yaw rate swings 0 ↔ 18 °/s against a coordinated ~10 °/s, sideslip to 8.5° (left break:
  ±2°). The bank target `phi_d` swings 28 ↔ 49° with it, because the heading-track term
  (`k_heading_track` × heading lag) feeds the turn rate `r_d`, and `phi_d` follows `r_d`.

**Candidate loop** (to verify): roll-in drops the nose → sink → collective up → nose up (1.4 s
later) → climb rate → collective down → nose down → sink … Collective in a break chases the
measured vertical acceleration: `a_u_d` is released to 0 (`(1 − break_release) × …`), but the
collective law still runs `c_dot = k_collective × (a_u_d − a_u)`, so "release" means "hold
vertical speed", not "leave the collective alone". The lift feed-forward `u_c_ff` also follows
`r_d`, which swings with the heading-track term. The higher the speed, the stronger the
pitch → sink link, which fits 224 km/h ringing more than 189 km/h did.

**Right vs left:** the left break at the same speed shows one small cycle (±4°), sideslip
±2°. The right break adds a large sideslip/yaw-rate swing. Same law both ways, so the
difference comes from the aircraft (torque, collective → yaw). Not explained yet.

**Card note:** both breaks were flown at ~225 km/h, not the card's ~190 km/h.
