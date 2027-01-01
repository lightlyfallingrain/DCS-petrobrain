# BL-22 stage 3: Mode 1 for the Gazelle (plan)

DCS World video game add-on: the simulated SA342 Gazelle; no real hardware. Inputs: `alignment.md`,
`notes.md`, `implementation.md`, `review.md`. Architect, on `f38942484`.

## Goal

Petrovich flies the Gazelle, PA off, from the hover to 150 km/h. Mi-24P and Mi-8 fly
bit-identically. Out of scope: E9, seats, engine failure.

**This increment:** a new speed order during the brisk start is obeyed visibly and at once.

## Built (details: `implementation.md`, the code)

- One `"SA342"` profile, gains, config directory and limits for the three types; rotor and turbine
  tables; the torque line on the gauge (93.5 %) with the lamp as backstop; PA off at the take and on
  at every hand-back, in Lua; the control mapping; the tool's `--gazelle` watch. Flown from 150 km/h
  to the hover, smooth (user).
- **Start out of the hover** (`speed_row`, `flight_law_one.lua`): while the plan gains, its forward
  bound is `hover_out_accel_mps2` 1.7 (nose -10°) up to 30 km/h of plan speed, `run_out_accel_mps2`
  3.0 (-17°) from 40 to 90, fading to the routine pace by 130 (`run_out_kmh`). Torque short: the
  existing lift sharing gives up speed, the nose rises. Bench: 100 km/h in 16 s, torque 91.8 %,
  no hunting. Not flown.
- **`lead_speed_mps` 4.0: agreed.** He trails the plan by `speed_trail_s` x its acceleration = 3.0
  m/s, and the clock starts waiting at `lead_wait_from` 0.8 x the lead: 2.4 m/s at the carried 3.0,
  3.2 at 4.0. Rule: lead at least trail x run value / 0.8, so a run value of 3.5 needs 4.4. It adds
  at most 2 km/h to the run-on below.

## Design: a new speed order during the start

**Finding.** Bench: "speed 0" at 47 km/h, he still reaches 87 km/h and rises 2.8 m. Two parts:

| Part | km/h | Cause |
|---|---|---|
| He trails the plan | 11 | by design: the plan is at 58 when he is at 47, and he ends on the plan |
| The plan eases off | 25 to 29 | from 3.0 m/s² at the jerk of 1.0 x the schedule, 0.8 m/s³ at 50 km/h: 4.5 s |

The nose does start up within a second, at 4.6 °/s; what the player sees is the speed still rising
for 5 s. Floor of any fix: the nose is never asked faster than 6 °/s, changing by 8 °/s²
(`nose_rate_max_deg_s`, `nose_accel_max_deg_s2`, the smoothness the user praised); at those, from -17°,
he gains at least 20 km/h.

**Change** (about 6 lines in `step_references`, `flight_law_one.lua:2407`, where "the plan's rate
points away from its goal" already stops the clock's wait): optional `one_law.speed_turn_jerk_mps3`.
While that condition holds, the speed row's jerk is at least this value and its snap at least 1.37 x
it. Once the plan's rate has crossed zero the ordinary row returns. Without the key nothing changes
(Mi-24P, Mi-8). It joins `ONE_LAW_KEYS`, `{ 1.0, 3.0 }`.

- **Value 2.0 m/s³:** the plan is level in 1.9 s and gains 13 km/h, ending near 71. That is
  quicker than the nose's own bounds, so the nose comes up at its ordinary 6 °/s and 8 °/s², no
  faster than any manoeuvre today, and closes on the wanted nose by `k_att`, without overshoot.
- **Expected, "speed 0" at 47 km/h:** nose rising within 0.5 s, through -10° after 1.5 s, level
  after 3.5 to 4 s; peak 72 to 75 km/h (25 above, was 40); height within 3 m.
- **Less is not cheap:** a nose rate of 9 °/s would save 4 km/h more and touches every manoeuvre.
  Not proposed.
- **After the peak** he slows at the routine pace, 0.4 to 0.5 m/s² there: about 50 s to the hover.
  That is the "quicker speed changes" value below, not this change, and is what the player will
  notice next.

**Related cases, same condition, same change:**

- "Speed 60" at 50 km/h: the plan (61) is above the goal; he peaks near 75 and comes back to 60.
- "Hover": a speed goal of 0; as "speed 0".
- Ground ahead bounding the goal under the plan: as above, and slowing for ground keeps its own pace.
- The tool's trip asks the speed flown, which is 11 km/h under the plan: the nose rises at once, the
  torque falls with it, he peaks about 25 km/h above and returns. Keep the trip as it is.
- Normal flight: only an order that reverses a speed change still building is affected ("speed 150",
  then "speed 100" before he is there). Holds, turns, climbs and single speed changes are untouched.

**Mi-8: same fault, milder, not changed.** Its start (2.2 m/s², same jerk rule) runs on by about
25 km/h after a stop order; its bench accepts that. Mi-24P has no brisk start.

**Balloon.** The nose rises 17° while the collective is high; the height loop brought 2.8 m at
4.6 °/s. At 6 °/s expect no less. Up is the safe side; bound 3 m on the bench. If it is more, lower
the value: nothing else is added.

## Secondary, values alone, each flown before shipped

- Turn bank 30: `flight_control.py:150` 20 to 30, regenerated `defaults.toml`; tool's bank trip 38.
  Missing: any turn above 20°.
- Quicker speed changes, both ways: the Mi-8's 2.4 (top level and `one_law`), `perf_slow_accel_mps2`
  3.0. Missing: a 10° flare (balloon, rotor speed, pedals). `one_law__speed_accel_cap_mps2` is live.

## Stages

1. to 4. Mechanism, values, slow flight, the start: done.
5. Flight (below).
6. The order during the start: mechanism with identity check; value and bench. Then the secondary values.

## Verification

- **Identity:** `lua_recorder.py` against `f38942484`, Mi-24P and Mi-8: 0 differing. Flight control
  tests only; full suites once the flight model is finished (user).
- **Flight** (500 m AGL, PA off):
  1. Ground: full right pedal, read argument 266.
  2. Hover to 100 with `run_out_accel_mps2` 2.2, then 3.0: nose, torque, height, pedals.
  3. Hover to 40; the goal in a hover turn and in a climb.
  4. 50 m, then 15 m AGL over flat ground (U10).
  5. Secondary values, stepped.
- **The flight measures for stage 6:**
  - Hover to 100 with "speed 0" at 50, and "speed 60" at 50, as built: peak speed, time to the peak,
    height gain, nose rate reached. Does the bench's 87 km/h and 2.8 m hold?
  - How far he trails the plan in the run (`ol_ref_spd` less `ol_vm`) and whether the clock waits
    (`ol_wait_spd`).
  - Collective, torque and rotor speed while the nose rises.
  - Does the nose follow 6 °/s from -17° (the pitch effect under 100 km/h is unverified)?
  - The user's words on how the stop looks.
- **Bench, stage 6** (`test_a_stop_during_the_start`, cells 0.7 to 1.5): "speed 0" at 47 km/h peaks
  under 77 km/h, height within 3 m, nose rate at most 6.5 °/s, no nose overshoot over 1°; "speed 60"
  at 50 ends at 60; a ground bound; 150-then-100 at 120 km/h reported against today's; every other
  case unchanged.

## Risks

- **The power estimate is rough** and the start is unflown: if nose and collective hunt at the
  line, lower `run_out_accel_mps2` in flight.
- Stage 6 leans on the nose bounds to shape the motion, not the plan: the bench toy may flatter it.
- The run-on stays about 25 km/h: near obstacles he still cannot stop short.
- Pedal stop, loaded weight and the pitch effect under 100 km/h unverified.
- A failed PA restore is silent: only the PA lamp shows it.

## Decisions Requiring User Input

**Answered** (U1 to U6, U8); U7, U9 to U11 run on their defaults:

- **U1** to **U5**, as in `notes.md`: variant, PA, torque lamp, cautious first profile, order.
- **U6.** One model for all three variants: *"Use the model developed now for all three."*
- **U7. Default, asked at merge:** the profile stays on the branch until the flight model is finished.
- **U8.** *"PA on immediately at hand back, always"*: also after an abnormal hand-back.
- **U9.** Default: -10° at the hover is a target; -17° until the plan eases, fading from 90 km/h.
- **U10.** Default: the brisk start at any height; flown at 500, 50, then 15 m.
- **U11. How quickly must he stop a start?** Default: nose up at once at the ordinary 6 °/s, speed
  peaking within 4 s about 25 km/h above, then the routine slowing. Shorter needs a faster nose
  everywhere.
