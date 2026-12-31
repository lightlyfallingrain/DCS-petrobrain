# Gazelle Mode 1: what the Mi-8 work taught

DCS World video game add-on: the simulated SA342 Gazelle; no real hardware. Input for the plan of
[BL-22](../../body-layer/ROADMAP/BL-22.md) stage 3, from [BL-21](../../body-layer/ROADMAP/BL-21.md).
Not started, nothing here is measured on the Gazelle.

Read next: Mi-8 [plan](../bl-21-mi8-mode1/plan.md),
[probe findings](../../aircraft-layer/research/2026-12-29-bl21-mi8-mode1-probe-findings.md), flights
`docs/acceptance/2026-12-3*-mi8-*.md` and `2026-12-29-sortie-feedback.md`; Gazelle
[gauge table](../../aircraft-layer/research/2026-12-30-bl22-gazelle-gauge-table.md).

## Order that worked

1. **Probe** on the ground, then in the air: adapt `aircraft-layer/dcs-export/Export.probe-mi8-mode1.lua`.
2. **Mechanism** changes that leave the other aircraft bit-identical, committed apart from values.
3. **Values**, checked on the bench only for gross faults and rotor limits.
4. **Short debug flights** (`debug-flight` skill): hold, 10° and 30° turns, ±50 km/h, ±50 m; then
   100 down to 25 km/h, hover, turns and climbs there, start out of the hover.

The user: *"test flight would tell more than guessing if the test model correct"*. Fly early.

## Traps, each cost a flight or a review

| Trap on the Mi-8 | For the Gazelle |
| --- | --- |
| Writes land off the command by the player's trim, different every flight. Unseen, it made the cyclic circle; the autopilot was blamed first | Compare command and argument in the first frames of a take. If offset: `write_bias_fast_axes` |
| Both seats read the same arguments, so the trim learner saw a cross-fade and never ran | Handled when both seats name the same arguments (`SAME_SEAT_ARGS`). Otherwise prove which set moves with whom |
| Slip ball sign opposite to the Mi-24P's: pedals ran away | Measure ball against sideslip before the first take (`slip_ball_sign`) |
| Collective argument runs 0 to 1 | `scale` / `offset` in `mode1_axes` |
| First probe flown with the stabilisation unpowered: its pitch and roll figures were useless | Record autopilot switches and lamps with every measurement; measure in the state he will fly in |
| `a_p`, `a_r` entered as totals, while the law adds `b_p`, `b_r` | Subtract the carried `b_*` at 1 g |
| Full collective pulled the rotor below its limit | `rpm_zero_pct` is a balance point: set it above the limit, never cap the collective |
| Airspeed read 116 km/h in a vortex ring at 10 km/h forward | `vrs_speed_source = "horizontal"` |
| Raising the pace needs both `speed_accel_cap_mps2` (top level and `one_law`) and `perf_slow_accel_mps2` above it | Same |
| Start out of the hover too slow | `hover_out_accel_mps2`, sized for about 10° nose down from this aircraft's own level nose. Mi-8 2.2; the same value is too much for the Mi-24P |
| Take with the stick far off pitched the nose to 26° | Take guard exists (`handback_trim`); tell the user, do not retry at once |

## What the Gazelle needs that the Mi-8 did not

- **Positions may not be readable.** Whether 74 / 71 / 266 / 104 or the per-seat set 407 to 414 move is
  open, and Mode 1 cannot capture the controls without them. **Settle this first**; likewise whether
  commands 2013 / 2014 / 2015 / 2087 move the controls, and their signs.
- **RPM reading.** `configure` in `flight_control.lua` switches Mode 1 off unless left and right engine
  arguments and one linear scale exist. Needed: one engine, piecewise tables, and a decision which rotor
  rpm counts as 100 %, because every law limit is in percent.
- **Three types, one profile.** `aircraft.lua`, `aircraft_config.py`, `flight_profile.lua` and the
  `*_BY_TYPE` limits all look up the exact type name. Unlisted types get the Mi-24P's limits, so a
  missing entry is silent and unsafe.
- **Autopilot can be switched off** (`PA_*` switches, arguments 31 to 34); the Mi-8's could not. On, a
  held stick may settle at an attitude (Mi-8) or not (Mi-24P): nudge the stick 3 s in both states.
- **Much lighter and quicker, one engine, enclosed tail rotor** (general knowledge). Bandwidths, lags and
  jerks copied from the Mi-24P's profile are the least trustworthy; watch pedal travel left in the hover.
- **Talk trigger:** none found in the cockpit, [AC-9](../../aircraft-layer/ROADMAP/AC-9.md) not started. The
  Mi-8 was flown with a joystick talk button and local playback.

## Files to touch

`profiles/<type>.lua` and `flight_profile.lua` (aircraft-layer), `config/rules/<type>/aircraft.toml`
(same equipment list, parity-tested), `*_BY_TYPE` in `belief/flight_control.py` with regenerated
`defaults.toml`, the seat tables in `tools/replay_one_law.py`, a bench like `test_mi8_bench_lua.py`.
Until `PROFILES[type].one_law` exists a take is refused.

## Decided by the user (2026-12-31)

- **Order:** Mode 1 before the talk triggers ([AC-9](../../aircraft-layer/ROADMAP/AC-9.md) later).
- **Variant first:** SA342M.
- **Autopilot:** PA channels off while Petrovich flies Mode 1. Probe and tune in that state.
- **Character:** nimble scout: about 30° of bank, quicker speed changes than the Mi-8 (50 km/h in
  about 8 s there), still inside the module's limits. Top speed and rotor limits come from the module
  and the probe.
- **How it flies (user):** *"Compared to Mi-8 and Mi-24, SA342 is light and small. It is nimble and
  responds fast to controls. It is also a bit underpowered and rotor RPM easily drops at high
  collective, but recovers fast when collective is lowered. There's a warning light for low RPM."*
  So: shorter lags and higher bandwidths than either Mi; the rotor rpm balance (`rpm_zero_pct`,
  `k_rpm`, `t_rpm_s`) matters more than on the Mi-8; the low-RPM lamp is a candidate input like the
  Mi-8's SAU lamp.
- Not asked, assumed from the Mi-8 (common code): entering the hover keeps a commanded barometric
  height, otherwise the height above ground as flown.
