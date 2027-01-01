# BL-22 stage 3: Mode 1 for the Gazelle (plan)

DCS World video game add-on: the simulated SA342 Gazelle; no real hardware. Inputs: `alignment.md`
(E1 to E8), `notes.md` and its research links. Architect, on `df9257afe`.

## Goal

Petrovich flies the Gazelle, PA off, at 100 to 150 km/h, steadily enough that the missing measurements
can then be flown through the debug API down to the hover. Mi-24P and Mi-8 fly bit-identically.

Out of scope: E9, a tuned hover, seats (AC-9), engine failure.

## Design

**1. One definition for three types (U6).** Every lookup takes the exact DCS name: profile file
(`aircraft.lua:65,77`), gains (`flight_profile.lua:1243`), config directory (`effector_registry.py:52`,
`aircraft_config.py:83,122`), limits (`flight_control.py:353`, falling back to the Mi-24P's). A name
map of SA342M, SA342L and SA342Minigun to `"SA342"` is added once in `aircraft.lua` and once beside
`aircraft_dir_name`, held equal by a parity test; other names map to themselves. Everything per
aircraft uses the key: `profiles/sa342.lua`, `PROFILES["SA342"]`, `config/rules/sa342/aircraft.toml`
(the directory already holding the Gazelle's switch table), `"SA342"` entries in the five `*_BY_TYPE`
tables. The reported type stays DCS's own. Tests: the three names give one profile table and equal
limits; every key with `flight_mode1` has a `one_law` block and an entry in every limit table, so
none reaches the fallback.

**2. Rotor and turbine.** `configure` refuses Mode 1 without two engine arguments and one linear scale
(`flight_control.lua:369-372,288,431`). Added: `engine_rpm_args.right` defaults to `left`; optional
`rotor_rpm_table` / `engine_rpm_table` (argument to percent, interpolated) replace the scale.
**100 % = 387 rotor rpm and 43500 turbine rpm**, the manual's regulated speeds, each a point of the
module's table. Measured in the air: rotor 97.6 to 100.5 %, turbine 98.6 to 101.9 %.

Percent limits: `rpm_zero_pct` 94, just above the dial's 361 rpm mark (93.3 %), 3.6 % under the
lowest rotor speed measured (untested: the rotor never sagged); `k_rpm`, `t_rpm_s`, the rate bound
and the engine factor (inert above 86 %) carried. The RLT lamp is not read (E5).

**3. Torque line.** A sixth line in `M.collective_rates` (`flight_law_one.lua:511`), in the same
minimum as the rotor line, so "lift available" and the height plan follow it. Without its keys there
is no line (as `ped`).

- Acts on the **gauge** (argument 16 through its table, boxed like the rotor reading,
  `flight_signals.lua:183`): `clamp(k_tq * (tq_zero_pct - torque), -c_pace, c_pace)`. Continuous:
  nothing to hunt on. No rate term: the trace gives torque = 20 + 90 x collective argument, lag
  0.05 to 0.2 s.
- The **lamp** (17) is the backstop for a wrong gauge reading. It blinks at a 0.25 s period, onset
  94.9 to 95.3 % by the gauge (trace, 30 edges), so "lit" is latched `tq_lamp_hold_s` after any lit
  sample; while lit the line is at most `-tq_lamp_rate`.
- A missing torque reading allows no raise. The collective is never capped by position.

**4. PA off and back on, in Lua.** Not `mode1_switch_hold.py`: it acts a poll late and not at all on
a lost link, when Lua hands back alone (`flight_control.lua:3665`). Optional profile field
`mode1_axes.ap_master` (device 7, command 3001, argument 31); without it nothing runs.

```mermaid
stateDiagram-v2
  off --> taking: take, preconditions pass
  taking --> taking: PA on, write off, wait (0.5 s at most)
  taking --> active: argument 31 reads off
  taking --> off: still on, refused "pa_on", PA written on
  active --> active: on again, write off (each 1 s, silent)
  active --> off: any cause, PA written on if on at the take
```

- **Readback:** argument 31 under 0.5. The wait uses the existing `taking` state, whose refusal is
  already the "precondition" unable (`flight_desired.lua:546`). He never writes an axis with PA on;
  a failed write costs a refused take.
- **Every exit:** one step ending `run_flight_control` compares the mode with last frame's, covering
  `request_release` (2645), every `release_take` reason (3000) and link loss. The restore is retried
  for 3 s, then logged. A mission stop writes nothing.
- Channel switches 32 to 34 are left alone: master on restores the player's set-up.

**5. Mapping** (`profiles/sa342.lua`; `command = scale x argument + offset`).

- Pitch: command 2013, argument 74, sign -1, `law_dir` 1.
- Roll: 2014, 71, sign 1, `law_dir` 1.
- Pedals: 2015, 266, sign 1, `law_dir` 1.
- Collective: 2087, 104, sign -1 (scale -2, offset 1), `law_dir` -1.

Commands then run as the Mi helicopters' do: `debug_api.lua` and `flight_test.py` need no change.
One control set and slip ball (argument 20) for both seats; `slip_ball_sign = 1` (+0.023 to +0.059
per degree of sideslip). **Seats are not wired:** with one control set the seat
changes nothing in Mode 1, and `ai_pilot_wheel.lua:805` calls the right seat "operator" while the
Gazelle's pilot sits right. AC-9 adds that.

**6. First values,** by `profile_with` on the Mi-24P's; everything not listed is carried, unmeasured
here. M measured, R rough, D derived, G guess.

- `a_r` = 493 (M: 596 / 573 deg/s² at 100 / 150, less `b_r` 92)
- `a_p`, `k_v_table` = 125, flat (R: one fit, 155 at 100, less `b_p` 30)
- `lift_cell` = 4.0 (M: 7.9 / 8.2 per argument, halved)
- `alpha_level_table` = 100: -0.6, 151: -1.9, 177: -5.2 (M)
- `ball_centre`, `ball_per_deg_k` = 0, 2.0e-6 (M, trace)
- `beta_rest_a`, `_b` = 0 (R: ball teaches the trim)
- `rho_d_table`; `rho_s_table` = 0.25, 0.3, 0.22 at 50, 100, 150; 0, 0.03 at 100, 150 (R: regression)
- Cross cells, `turn_ped_scale` = 0 (G: neutral)
- `write_bias_seed` = none (M: writes land on the command)
- Pedal stop seeds = ±1.0 (G: largest pedal flown 0.78)
- `tq_zero_pct`, `k_tq` = 94, 0.04 (D: 1 % under the lamp; 1.8 /s against 0.2 s lag, no overshoot)
- `tq_lamp_hold_s`, `tq_lamp_rate` = 0.5 s, 0.1 /s (D: two blink periods)
- Routine climb, descent = 5 m/s (R: 5 m/s at 76 % torque)
- `best_climb_kmh` = 120 (G)
- VRS, hand-back sink = 1.5 to 3 m/s by horizontal speed; 4.5 (Mi-8's)
- Limits = top 180, stall 210, bank 20 (D: fastest trim 177)
- Pace, bandwidths, lags, jerks = carried (G)

**Safe error:** a cell too high makes him sluggish, too low raises the loop gain; the law holds from
0.7 to 1.5 of the true effect. **Below 100 km/h nothing is tuned:** cells and level nose are held
flat; the pedal need rises from 0.13 at 100 km/h to 0.6 at 60, six times faster than the carried
speed term gives, so speed must come down gently; the hover needs about 78 % torque.

## Stages

Mechanism and values are separate commits.

1. Mechanism: name map both sides, parity and no-fallback tests (point 1).
2. Mechanism: single engine, rpm tables (point 2).
3. Mechanism: torque reading, lamp latch, line; trace fields appended; `tq_zero_pct`, `k_tq` in
   `ONE_LAW_KEYS` (point 3).
4. Mechanism: PA step (point 4).
5. Values: `profiles/sa342.lua`, `PROFILES["SA342"]`, `sa342/aircraft.toml`, limit entries with
   regenerated `defaults.toml`, `replay_one_law.py` tables, `test_sa342_bench_lua.py`.
6. Flight: debug flights; skill text: the 60 km/h guard applies only to manoeuvres begun above
   100 km/h (`flight_test.py:468`).

## Verification

- **Identity:** no existing test's expected value changes; `test_mi24p_values_stay_bit_identical` and
  the law suites pass at every mechanism commit; Mi-24P and Mi-8 toy runs give byte-equal written
  commands before and after each (`implementation.md`).
- **Bench, before any flight:** each law demand moves its argument the right way through the real
  profile; both tables return the gauge's points; a full-demand climb on a toy with the fitted torque
  map and 0.2 s lag settles at or under 95 %, never 100 %; a blinking lamp; a missing reading; every
  edge of the PA diagram, one restore, none when it was off; hold, 30° turn, ±50 m, ±30 km/h at 100
  and 150 with cells at 0.7 and 1.5 of the toy's.
- **The first flight shows instead:** the PA write and how fast argument 31 follows, a take with PA
  on, hunting (E2), the torque line in a climb, yaw in turns and climbs. Then 80, 60, 50, 40,
  25 km/h and the hover, each held 20 s.

## Risks and open facts

- **PA write unproven.** Cheapest check: one `cockpit_switch` (`effectors.lua:239`) and a read of
  arguments 31 and 8 on the ground.
- **A failed restore is silent** (E8); the PA alarm lamp stays lit.
- **Pitch, pedal and lag values** are least trustworthy; weight and pedal stop are unknown; SA342L
  and Minigun fly unmeasured.

## Decisions Requiring User Input

**Answered** (U1 to U6), 2026-12-31 and 2027-01-01:

- **U1.** SA342M first. **U2.** PA off while he flies: master off at the take, back on at handback
  if it was on. **U3.** Power up to the torque lamp; lit, collective down; 100 % the ceiling.
  **U4.** First profile cautious, 100 to 150 km/h, then measurements by debug API. **U5.** Mode 1
  before the talk triggers.
- **U6.** One model for all three variants: *"Use the model developed now for all three."*
- **U7. Open.** May this profile reach `main` before slow flight and the hover are measured? The
  player could then hand over below 100 km/h on untuned values. Recommended: branch only until then.
