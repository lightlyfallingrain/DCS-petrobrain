# BL-22 stage 3: Mode 1 for the Gazelle (plan)

DCS World video game add-on: the simulated SA342 Gazelle; no real hardware. Inputs: `alignment.md`,
`notes.md`, `implementation.md`, `review.md`. Architect, on `8ca694946`.

## Goal

Petrovich flies the Gazelle, PA off, from the hover to 150 km/h. Mi-24P and Mi-8 fly
bit-identically. Out of scope: E9, seats, engine failure.

**This increment:** the start out of the hover as the user flies it (`notes.md`): nose about -10°
at first, -15 to -20° from about 25 km/h, both eased by the torque limit; smoothness elsewhere kept.

## Built (details: `implementation.md`, the code)

One `"SA342"` profile, gains, config directory and limits for the three types; rotor and turbine
tables; the torque line on the gauge (`tq_zero_pct` 93.5, `k_tq` 0.03) with the lamp as backstop; PA
off at the take and on at every hand-back, in Lua; the control mapping; first values; the tool's
`--gazelle` watch. Flown from 150 km/h to the hover, smooth (user).

## Design: the start out of the hover

**Why it is slow.** `speed_row` (`flight_law_one.lua:1624`) bounds the speed plan's acceleration.
The profile has no `hover_out_accel_mps2`, so at the hover the bound is the carried top-level
`speed_accel_cap_mps2` 1.4 x the schedule's 0.3 = 0.42 m/s². Trace: 0.55 m/s² asked, nose -4°,
`ol_lim` "torque" then "pace", sharing never active, 50 s to 100 km/h.

**Values alone do not do it.** The existing start value is highest at the hover and fades by λ to the
routine pace at 80 km/h: the opposite of the technique.

**Addition** (about 15 lines in `speed_row`, none in `flight_control.lua`): optional
`one_law.run_out_accel_mps2` and `one_law.run_out_kmh = { k1, k2, k3, k4 }`. With both, while
`gaining`, at any λ, the forward bound is `max(routine, shape)`, shape read at the **plan's own
speed** (`nx.ref_spd.x`; nothing measured, so nothing to hunt on): `hover_out_accel_mps2` up to k1,
linear to `run_out_accel_mps2` at k2, held to k3, linear to 0 at k4. Jerk and snap keep today's rule.
Without `run_out_accel_mps2` today's branch runs untouched (Mi-8; the Mi-24P has neither). The
speed-up for control keeps precedence. `run_out_accel_mps2 = { 1.0, 3.5 }` joins `ONE_LAW_KEYS`, so
both levels are set in flight.

| Value | Set | Derivation |
|---|---|---|
| `hover_out_accel_mps2` | 1.7 | g x tan 10° (user). Power: about 90 % at 10 km/h, 3.5 % under the line |
| `run_out_accel_mps2` | 3.0 | g x tan 17°, middle of -15 to -20; 3° left to the -20° nose limit for the speed correction |
| k1, k2 | 30, 40 | Plan speed; it leads the aircraft by about 6 km/h (`speed_trail_s` x 1.7), so about 25 flown (user). The step builds at 0.85 m/s³, under the jerk's 1.0 and the 6 °/s nose rate |
| k3, k4 | 90, 130 | Power for 3.0 m/s² reaches the line near 100 km/h; the shape meets the routine pace near 120 |

Power estimate (rough): 1 % torque is about 2.15 W/kg (climb of 5 m/s at 150 km/h: 76 against 53 %);
need = flown trim + a x v / 2.15 + the tilt's share. 3.0 m/s² gives 92 % at 30 km/h, 84 at 40 to 60,
91 at 90, 94 at 100; at 20 km/h it would be 93, hence k1. Expected: 0 to 100 km/h in about 17 s.
Speed-ups starting under 130 km/h become brisker too; slowing is untouched.

**Torque eases the nose (existing).** `share_lift` takes a lift shortage from the wanted
accelerations; a speed change gives fully, a held height less the further it is off its goal. Lift available
falls continuously to the measured load as the gauge nears 93.5 %, so the nose rises in proportion:
the user's "nose a bit higher". For these accelerations it starts 1 to 3 % under the line. The plan's
clock waits when he trails by 3 m/s (`lead_speed_mps`), so nothing winds up. A hover that needs 94 %
still does not start (`implementation.md`): unchanged.

**Nose back up (existing).** The plan brakes by its own stop distance: from 3.0 m/s² it starts easing
about 40 km/h before the goal, at 0.7 m/s³, the nose rising about 4 °/s. Small goals never reach the
run value. A goal in a turn or climb shares lift by the same table; each gives in proportion.

**Pedals.** Flown: 0.50 at the hover, peak 0.57 at 27 km/h and 77 % torque. At 93.5 % there:
16 % more is 0.36 of command x `rho_d` 0.25 to 0.3 = about 0.68. Under the 0.78 flown; the stop itself
is unverified. The pedal line protects only against the seeded 1.0: read the stop on the ground first.

**Near the ground (existing).** The floor in force is the lower of the floor limit and an AGL goal;
10 % under it the floor's need takes the lift and speed gives. Ground ahead bounds the speed goal and
asks the climb. Not covered: obstacles; the rotor tip is 1.5 m lower at -17°.

**Limits for the test** (`flight_test.py`, orchestrator): nose trip stays 25° (law limit 20,
hand-back 30). The 90 % slow trip would stop this: use 94.5 % and the lamp at every speed. Add height
5 m under the goal. A trip commands the speed flown, at least 60 km/h: "100" is what is being flown.

**Secondary, values alone, each flown before shipped:**

- Turn bank 30: `flight_control.py:150` 20 to 30, regenerated `defaults.toml`; tool's bank trip 38.
  Break stays 30, hand-back 45. Missing: any turn above 20°, its torque and height hold.
- Quicker speed changes, both ways: the Mi-8's 2.4 (top level and `one_law`) and
  `perf_slow_accel_mps2` 3.0. Missing: a 10° flare (balloon, rotor speed with the collective
  falling, pedals), and the pitch effect under 100 km/h (true value up to 1.5 x the shipped).
  `one_law__speed_accel_cap_mps2` is live, so step it in flight first.

## Stages

1. to 3. Mechanism, values, slow flight: done.
4. The start: mechanism with identity check (one commit); values and bench (one commit); tool limits.
5. Flight, then the secondary values.

## Verification

- **Identity:** `lua_recorder.py` against `8ca694946`, Mi-24P and Mi-8: 0 differing. Flight control
  tests only; full suites once the flight model is finished (user).
- **Bench** (`test_sa342_bench_lua.py`, toy with the flown torque by speed, lag 0.05 and 0.2 s, cells
  0.7 to 1.5), gross faults only:
  - 0 to 100, hover at 86 %: nose -8 to -12° until 25 km/h flown, -15 to -20° by 45; at 97 km/h
    within 22 s; overshoot under 3 km/h; height within 2 m; torque at most 94.5 %, lamp dark.
  - Hover at 90, 92, 93 %: nose higher, settled (ripple under 1° and 1 % torque); 100 reached.
  - 0 to 20 and 0 to 40: nose above -12°; "speed 0" at 50 km/h ends it without 2 m of climb.
  - Goal in a hover turn, in a 20° turn at 60 km/h, in a 5 m/s climb: no hand-back, torque as above.
  - AGL goal 10 m: never under 9 m.
  - 100 to 150 and every slowing case: nose and time reported against today's.
- **Flight** (500 m AGL, PA off, new tool limits):
  1. Ground: full right pedal, read argument 266.
  2. Hover to 100 with `run_out_accel_mps2` 2.2, then 3.0: nose, torque, height, pedals.
  3. Hover to 40; hover to 100 with "speed 0" at 50.
  4. The goal in a hover turn and in a climb.
  5. 50 m, then 15 m AGL over flat ground (U10).
  6. Secondary values, stepped.

## Risks

- **Power estimate rough:** one climb and five trims. The sharing covers the error; if nose and
  collective hunt at the line, lower `run_out_accel_mps2` in flight.
- Lift available reads high at the hover (trace: 11 % against about 7 % at the line), so sharing
  starts late and the collective's raise is slow there: a brief sag is possible. The bench bounds it.
- Pedal stop, loaded weight and the pitch effect under 100 km/h unverified.
- A failed PA restore is silent: only the PA lamp shows it.

## Decisions Requiring User Input

**Answered** (U1 to U6, U8); U7, U9, U10 run on their defaults:

- **U1** to **U5**, as in `notes.md`: variant, PA, torque lamp, cautious first profile, order.
- **U6.** One model for all three variants: *"Use the model developed now for all three."*
- **U7. Default, asked at merge:** the profile stays on the branch until the flight model is finished.
- **U8.** *"PA on immediately at hand back, always"*: also after an abnormal hand-back.
- **U9. How long is the low nose held, and is -10° at the hover a target?** Default: -10° is the
  target even with torque to spare; -17° until the plan eases toward the goal, fading from 90 km/h.
- **U10. The brisk start at any height?** Default: yes, no height rule; flown at 500, 50, then 15 m.
