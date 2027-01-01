# BL-22 stage 3: Mode 1 for the Gazelle (plan)

DCS World video game add-on: the simulated SA342 Gazelle; no real hardware. Inputs: `alignment.md`
(E1 to E8, P1, P2), `notes.md` and its links. Architect, on `4da37eab7`.

## Goal

Petrovich flies the Gazelle, PA off, at 100 to 150 km/h, steadily enough to fly the missing
measurements through the debug API down to the hover. Mi-24P and Mi-8 fly bit-identically. Out of
scope: E9, a tuned hover, seats, engine failure.

## Design

**1. One definition for three types (U6).** Every lookup takes the exact DCS name: profile file
(`aircraft.lua:65,77`), gains (`flight_profile.lua:1243`), config directory (`effector_registry.py:52`,
`aircraft_config.py:83,122`), limits (`flight_control.py:353`, falling back to the Mi-24P's). A map of
SA342M, SA342L and SA342Minigun to `"SA342"` is added in `aircraft.lua` and beside
`aircraft_dir_name`, with a parity test; other names map to themselves. Profile file, `PROFILES`,
`config/rules/sa342/aircraft.toml` and the five `*_BY_TYPE` tables use the key; the reported type
stays DCS's. Tests: the three names give one profile and equal limits; every `flight_mode1` key has
a `one_law` block and every limit entry.

**2. Rotor and turbine.** `configure` refuses Mode 1 without two engine arguments and one linear scale
(`flight_control.lua:369-372,288,431`). Added: `engine_rpm_args.right` defaults to `left`; optional
`rotor_rpm_table` / `engine_rpm_table` (argument to percent) replace the scale. **100 % = 387 rotor
rpm and 43500 turbine rpm**, the manual's regulated speeds, both table points. Measured: rotor 97.6
to 100.5 %, turbine 98.6 to 101.9 %. `rpm_zero_pct` 94: just above the dial's 361 rpm mark, 3.6 %
under the lowest rotor speed measured; untested. `k_rpm`, `t_rpm_s`, rate bound and engine factor
(inert above 86 %) carried. The RLT lamp is not read (E5).

**3. Torque line.** A sixth line in `M.collective_rates` (`flight_law_one.lua:511`), in the rotor
line's minimum, so "lift available" follows it. Without its keys, no line.

- On the **gauge** (argument 16 through its table, boxed, `flight_signals.lua:183`): `clamp(k_tq * (tq_zero_pct - torque), -c_pace, c_pace)`. Continuous:
  nothing to hunt on. No rate term: torque = 20 + 90 x collective argument, lag 0.05 to 0.2 s (trace).
- The **lamp** (17) backs up a wrong gauge reading. It blinks at a 0.25 s period from 94.9 to 95.3 %
  (trace); "lit" is latched `tq_lamp_hold_s`, and while lit the line is at most `-tq_lamp_rate`.
- A missing reading allows no raise. No position cap on the collective.

**4. PA off and back on, in Lua.** Not `mode1_switch_hold.py`: it acts a poll late and never on a
lost link, when Lua hands back alone (`flight_control.lua:3665`). Optional profile field
`mode1_axes.ap_master` (device 7, command 3001, argument 31).

```mermaid
stateDiagram-v2
  off --> taking: take, preconditions pass
  taking --> taking: PA on, write off, wait (0.5 s at most)
  taking --> active: argument 31 reads off
  taking --> off: still on, refused "pa_on", PA written on
  active --> active: on again, write off (each 1 s, silent)
  active --> off: any cause, PA written on if on at the take
```

- **Readback:** argument 31 under 0.5. The refusal is the existing "precondition" unable
  (`flight_desired.lua:546`).
- **Every exit:** one step ending `run_flight_control` compares the mode with last frame's, covering
  `request_release` (2645), every `release_take` reason (3000) and link loss. The restore is retried
  3 s, then logged. A mission stop writes nothing; switches 32 to 34 stay untouched.
- **After an upset (P2):** whether the PA holds the attitude it is switched on at is unknown. Built
  as asked, at every handback; U8 adds one condition.

**5. Mapping** (command, argument, sign, `law_dir`): pitch 2013, 74, -1, 1; roll 2014, 71, 1, 1;
pedals 2015, 266, 1, 1; collective 2087, 104, -1 with scale -2 and offset 1, -1. Commands then run
as the Mi helicopters' do, so the debug tools need no change. One control set and slip ball
(argument 20) for both seats; `slip_ball_sign = 1` (+0.023 to +0.059 per degree of sideslip).
**Seats are not wired:** one control set makes them moot, and `ai_pilot_wheel.lua:805` would call
the right-seat pilot "operator" (AC-9).

**6. First values,** by `profile_with` on the Mi-24P's; the rest is carried. M measured, R rough,
D derived, G guess.

- `a_r` = 493 (M: 596 / 573 deg/s² at 100 / 150, less `b_r` 92)
- `a_p`, `k_v_table` = 125, flat (R: one fit, 155 at 100, less `b_p` 30)
- `lift_cell` = 4.0 (M: 7.9 / 8.2 per argument, halved)
- `alpha_level_table` = 100: -0.6, 151: -1.9, 177: -5.2 (M)
- `ball_centre`, `ball_per_deg_k` = 0, 2.0e-6 (M); `beta_rest_a`, `_b` = 0 (R: ball teaches the trim)
- `rho_d_table`; `rho_s_table` = 0.25, 0.3, 0.22 at 50, 100, 150; 0, 0.03 at 100, 150 (R: regression)
- Cross cells, `turn_ped_scale` = 0 (G: neutral); pedal stop seeds = ±1.0 (G: largest flown 0.78)
- `write_bias_seed` = none (M: writes land on the command)
- `tq_zero_pct`, `k_tq` = 94, 0.04 (D: 1 % under the lamp; 1.8 /s against 0.2 s lag, no overshoot)
- `tq_lamp_hold_s`, `tq_lamp_rate` = 0.5 s, 0.1 /s (D: two blink periods)
- Routine climb, descent = 5 m/s (R: 5 m/s at 76 % torque); `best_climb_kmh` = 120 (G)
- VRS, hand-back sink = Mi-8's (1.5 to 3 m/s by horizontal speed; 4.5)
- Limits = top 180, stall 210, bank 20 (D: fastest trim 177); hand-back bank 45, break bank 30
- Pace, bandwidths, lags, jerks = carried (G)

**Safe error:** a cell too high makes him sluggish; the law holds from 0.7 to 1.5 of the true
effect. **Below 100 km/h** cells and level nose stay flat; the pedal need rises from 0.13 at
100 km/h to 0.6 at 60, six times the carried term.

**7. Protection below 100 km/h (P1).** Verified: the law hands back only beyond 60° bank or 30° nose
(`flight_profile.lua:895-896`); the tool's guard (`flight_test.py:67-68`, same limits) runs only
inside a manoeuvre (577) and only releases debug holds (522). The probe's 54° bank trips neither.

- **The law keeps flying:** it always steers back inside 20° bank and ±20° nose.
- **The tool commands 100 km/h** (testing aid): a watch on `goal --wait` and the hold after it.
  Beyond 30° bank, 25° nose or the existing sink, yaw and floor limits it says speed 100 and exits 3,
  the law still flying. Mi defaults stay.
- **The law hands back** at 45° bank (over twice the turn bank; break bank lowered to 30 keeps the
  Mi-24P's margin) and 30° nose (10° past the nose limit). Last resort: it gives the aircraft to a
  player who cannot hold it steady.

Slow steps: 500 m AGL, floor 300 m, PA off at the take; the first trip ends the sequence. A player's
slow goal has only the first and third layer: hence U7.

## Stages

1. Mechanism, one commit each: points 1, 2, 3 (trace fields appended; `tq_zero_pct`, `k_tq` in
   `ONE_LAW_KEYS`) and 4.
2. Values: profile, gains, `aircraft.toml`, limit entries with regenerated `defaults.toml`,
   `replay_one_law.py` tables, `test_sa342_bench_lua.py`.
3. Flight: the goal watch; debug flights; skill text: the 60 km/h guard holds only for manoeuvres
   begun above 100 km/h.

## Verification

- **Identity, every mechanism commit:** no existing expected value changes; the law suites and
  `test_mi24p_values_stay_bit_identical` pass; Mi-24P and Mi-8 toy runs write byte-equal commands.
- **Bench, before any flight:** each law demand moves its argument the right way through the real
  profile; both tables return the gauge's points; a full-demand climb on a toy with the fitted torque
  map and 0.2 s lag settles at or under 95 %; a blinking lamp; a missing reading; every PA edge;
  hold, 30° heading change, ±50 m, ±30 km/h at 100 and 150, cells at 0.7 and 1.5 of the toy's.
- **The first flight shows instead:** the PA write and how fast argument 31 follows; a take with PA
  on and a handback with restore, first from trimmed flight; the PA switched on at 15° bank (does it
  hold the bank?); hunting (E2); the torque line in a climb; yaw. Then 80 km/h down to the hover in
  steps, each held 20 s.

## Risks

- **PA write unproven.** Cheapest check: one `cockpit_switch` (`effectors.lua:239`), reading
  arguments 31 and 8 on the ground.
- **Silent** (E8): a failed restore, and the PA switched off again in flight. Only the PA lamp
  shows them; say so in the test instructions.
- Loaded weight and pedal stop are unknown.

## Decisions Requiring User Input

**Answered** (U1 to U6):

- **U1** SA342M first, **U2** PA master off at the take and on at handback if it was on, **U3**
  power up to the torque lamp, **U4** cautious first profile, **U5** Mode 1 before the talk triggers:
  as in `notes.md`.
- **U6.** One model for all three variants: *"Use the model developed now for all three."*
- **U7. Default, asked at merge:** the profile stays on the branch until slow flight and the hover
  are measured.
- **U8. Open.** After an abnormal hand-back (bank, nose, yaw, sink), restore the PA at once as asked,
  or only once inside 20° bank and 10° nose? Recommended: the second, if the 15° test shows the PA
  holds the bank.
