# Gazelle Mode 1: what the Mi-8 work taught

DCS World video game add-on: the simulated SA342 Gazelle; no real hardware. Input for the plan of
[BL-22](../../body-layer/ROADMAP/BL-22.md) stage 3, from [BL-21](../../body-layer/ROADMAP/BL-21.md).
First Gazelle data:
[probe findings](../../aircraft-layer/research/2027-01-01-bl22-gazelle-mode1-probe-findings.md).

Read next: Mi-8 [plan](../bl-21-mi8-mode1/plan.md),
[probe findings](../../aircraft-layer/research/2026-12-29-bl21-mi8-mode1-probe-findings.md), flights
`docs/acceptance/2026-12-3*-mi8-*.md` and `2026-12-29-sortie-feedback.md`; Gazelle
[gauge table](../../aircraft-layer/research/2026-12-30-bl22-gazelle-gauge-table.md).

## Order that worked

1. **Probe**: done.
2. **Mechanism** changes that leave the other aircraft bit-identical, committed apart from values.
3. **Values**, checked on the bench only for gross faults and rotor limits.
4. **Short debug flights** (`debug-flight` skill): hold, 10° and 30° turns, ±50 km/h, ±50 m; then
   100 down to 25 km/h, hover, turns and climbs there, start out of the hover.

Fly early (user).

## Traps, each cost a flight or a review

| Trap on the Mi-8 | For the Gazelle |
| --- | --- |
| Slip ball sign opposite to the Mi-24P's: pedals ran away | Measure ball against sideslip before the first take (`slip_ball_sign`) |
| `a_p`, `a_r` entered as totals, while the law adds `b_p`, `b_r` | Subtract the carried `b_*` at 1 g |
| Full collective pulled the rotor below its limit | `rpm_zero_pct` is a balance point: set it above the limit, never cap the collective |
| Airspeed read 116 km/h in a vortex ring at 10 km/h forward | `vrs_speed_source = "horizontal"` |
| Raising the pace needs both `speed_accel_cap_mps2` (top level and `one_law`) and `perf_slow_accel_mps2` above it | Same |
| Start out of the hover too slow | `hover_out_accel_mps2`, sized for about 10° nose down from this aircraft's own level nose. Mi-8 2.2; the same value is too much for the Mi-24P |
| Take with the stick far off pitched the nose to 26° | Take guard exists (`handback_trim`); tell the user, do not retry at once |

## What the Gazelle needs that the Mi-8 did not

- **Positions are readable** (arguments 74 / 71 / 266 / 104) and the commands work; signs in the findings.
- **Torque limits before the rotor does.**
- **Three types, one profile.** `aircraft.lua`, `aircraft_config.py`, `flight_profile.lua` and the
  `*_BY_TYPE` limits all look up the exact type name. Unlisted types get the Mi-24P's limits, so a
  missing entry is silent and unsafe.
- **Autopilot can be switched off** (`PA_*` switches, arguments 31 to 34); the Mi-8's could not. On, a
  held stick may settle at an attitude (Mi-8) or not (Mi-24P): nudge the stick 3 s in both states.
- **Much lighter and quicker, one engine, enclosed tail rotor** (general knowledge). Bandwidths, lags and
  jerks copied from the Mi-24P's profile are the least trustworthy; watch pedal travel left in the hover.

## Files to touch

`profiles/<type>.lua` and `flight_profile.lua` (aircraft-layer), `config/rules/<type>/aircraft.toml`
(same equipment list, parity-tested), `*_BY_TYPE` in `belief/flight_control.py` with regenerated
`defaults.toml`, the seat tables in `tools/replay_one_law.py`, a bench like `test_mi8_bench_lua.py`.
Until `PROFILES[type].one_law` exists a take is refused.

## Decided by the user (2026-12-31)

- **Order:** Mode 1 before the talk triggers ([AC-9](../../aircraft-layer/ROADMAP/AC-9.md) later).
- **Variants (2027-01-01):** one model for all three: *"In DCS the different Gazelle models are very near
  each other flight charasteristic wise. Use the model developed now for all three."* Measured on the SA342M.
- **Autopilot:** PA channels off while Petrovich flies Mode 1. Probe and tune in that state.
- **Character:** nimble scout: about 30° of bank, quicker speed changes than the Mi-8 (50 km/h in
  about 8 s there), still inside the module's limits. Top speed and rotor limits come from the module
  and the probe.
- **Torque (2027-01-01):** *"it's actually the over torque warning that must be watched, I remembered
  wrong"*; *"up to 100% ok, if the light lits, back off collective"*. Torque lamp 17 blinks from 95 %,
  steady from 100 %. So: full use of power until the lamp lights, then collective down.
- **After the flight to the hover (2027-01-01):** *"flight was very smooth, this is already very good
  flight control. Acceleration [out] of hover is slow, what I do: initially nose to about -10 deg, limited
  by torque limit. If torque limits, nose a bit higher. When speed gains, ~25 km/h, nose down to -15..-20
  deg. again limited by torque limits. That gets good acceleration."*
- **Slowing down (2027-01-01):** *"Slowing down should use higher pitch angles, similar to acceleration
  but up."* Shown 14° and 16 to 17°: *"use firmer"* (3.0).
- **Descent (2027-01-01):** *"Descend rate could be doubled"* (flown at 5 m/s).
- **Verdict:** *"I'm very satisfied with Petrobrain SA342 flight"*; after the last flight (2027-01-02):
  *"This is good, further tests not needed"*. Merge: they see the reviews first.
  R6 and 10 m/s (R5) wait: *"actual flight testing will show if needed"*.
- **How it flies (user):** light, small, nimble, responds fast, a bit underpowered. So shorter lags and
  higher bandwidths than either Mi.
