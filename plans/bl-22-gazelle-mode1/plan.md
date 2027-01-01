# BL-22 stage 3: Mode 1 for the Gazelle (plan)

DCS World video game add-on: the simulated SA342 Gazelle; no real hardware. Inputs: `notes.md`,
`implementation.md`, `review.md`, the flights in `aircraft-layer/research/`. Architect, on
`36cb334dc`.

## Goal

Petrovich flies the Gazelle, PA off, from the hover to 150 km/h. Mi-24P and Mi-8 fly
bit-identically: every addition is an optional `one_law` key. Out of scope: E9, seats, engine failure.

**This increment:** descend at up to 10 m/s (user: *"Descend rate could be doubled"*) and still stop
safely when a slower speed is ordered on the way down.

## Built and flown (details: `implementation.md`, the research notes)

One `"SA342"` profile for three types; torque line at 93.5 %; PA off at the take, on at every
hand-back; the start out of the hover (-10°, then -17°); firm slowing (3.0 m/s², *"use firmer"*); the
quick turn-round on a new speed order; speed before climb; turn bank 30°; the ground read at the
speed he is going to, on the speed plan's clock, with `best_climb_kmh` 70. Flown at 500, 50 and
15 m (user: *"very satisfied"*). Rising ground is benched only.

**Accepted limits (heavy aircraft, strict xfails):**

- A hover needing over 93.5 % torque ignores a speed order.
- **Hover at 93 % (U17):** a 20 % rise from 60 m leaves 4.2 m, 30 % reaches him (-5.1 m). Over
  92.5 % no start toward rising ground within 300 m.
- 30 m ridge at 92 %: 5.1 m (7.5 with the slow start). A rise that begins within 20 m of a 15 m
  hover costs 3 m. Crests between the grid's 200 m rows: U16.

## Descent: cause

The sink bound (`height_row`) follows the speed flown: the routine rate from 80 km/h, 3.0 m/s at
50, 1.5 at rest. A slowing takes him from 80 to 50 km/h in 2.8 s; the sink would have to fall by
7 m/s in that time, and the height plan gives back about 1 m/s².

## Descent: design

One optional key, `one_law.sink_speed_tol_mps` (0.2; live 0 to 1), switches on two rules. Without
it nothing changes.

1. **The sink is bounded by the speed he is going to** (`height_row`'s key, set in
   `step_references`): the lower of the speed flown and the speed ordered (as prototyped: before
   the ground's bound and rule 2). A slower order starts arresting the sink in the same step; a descent
   ordered during a slowing never builds more sink than the ordered speed allows. The hand-back
   check keeps the speed flown.
2. **The speed waits for the sink** (`step_references`, where the goal flown is set): while
   slowing, the speed goal flown is at least the speed whose bound equals the present sink (the
   larger of the measured one and the height plan's) less the tolerance: the bound's own line read
   backwards. Never above the speed plan's present speed, so it only holds, never speeds him up.

Each alone fails: rule 1 alone hands back from 100 km/h (sink 4.8 to 5.6 at 50 km/h); rule 2 alone
holds 40 to 50 km/h until the descent is over (stop after 49 s).

**Untouched:** a stop from level flight (identical to 0.1 s); the height plan's own braking, so
the ordered height is not overflown; the floor's and the ground's needs, which still take the lift
first.

**No bound from the collective left.** On its stop the sink stays under the plan and the height
clock waits; level-offs stay clean. The cost is rotor speed, which the bench does not model: that
decides the rate.

## Verified (bench prototype in a scratch copy of the law; cells 1.0; flown plant 0.23 / pessimistic 0.42)

| Case | Rate | Sink at 50 km/h (limit 3.0) | Over the slow limits | Stop after | Hand-back |
|---|---|---|---|---|---|
| "Speed 0" in a descent at 100, today | 5 | 3.9 / 3.9 | 0.9 | 14.4 s | no |
| the same, today | 10 | 8.3 / 6.8 | 5.3 / 4.0 | | **yes** |
| the same, both rules | 5 | 1.6 / 1.6 | 0.1 / 0.0 | 14.7 / 14.6 s | no |
| | 7.5 | 1.6 / 1.6 | 0.1 / 0.0 | 16.5 / 16.6 s | no |
| | 10 | 1.7 / 1.9 | 0.0 / 0.0 | 20.4 / 24.1 s | no |
| from 150, both rules | 10 | 1.8 / 2.1 | 0.0 / 0.0 | 20.3 / 22.7 s | no |
| "50 m down" 6 s into a slowing from 150 | 10 | 1.9 / 1.9 | 0.0 | 20.4 / 20.5 s | no |

- Cells 0.7 and 1.5 at 10: over at most 0.2, stop within 21.6 s.
- **The 1 m/s excess at 5 m/s is gone** (0.0 to 0.1).
- A stop in a 10 m/s descent takes 2 to 10 s longer than from level flight: the wait for the sink.
- "Speed 0" in a descent toward ground rising 20 to 35 %: no hand-back.

**Plain descent, lowest collective:**

| Rate | Flown plant, 100 / 150 km/h | Pessimistic plant |
|---|---|---|
| 7.5 | 0.10 / 0.11 | on the stop for 31 s / 2.4 s |
| 10 | 0.03 / 0.04, sink 10.1 | on the stop for 29 s; sink only 7.6 / 8.2 |

Flown: 0.24 at 5 m/s; 0.12 in a flare, rotor 100.3 %.

## Rate

**Ship `routine_descent_rate_mps` 7.5; step to 10 in flight** (U18). 7.5 keeps the collective at
the flown flare's lowest; 10 leaves 0.03 on the optimistic plant and sits on the stop on the other,
and no law line guards a rotor overspeed. `routine_descent_rate_mps = { 3.0, 10.0 }` joins
`ONE_LAW_SHARED_KEYS`, so the step needs no install. 10 becomes the value if the flight shows
collective at least 0.05 and rotor under 101 % at 100 and 150 km/h.

## Break bank (side question): leave it at 30

A break still differs from a turn: it rolls in faster, never gives speed and gives height first.
At 40 its roll-in overshoot (2.5° benched) comes within 3° of the 45° hand-back and passes the
flight tool's trip at 38°; a 30° turn already takes 75 % torque. To raise it later: hand-back 55,
tool trip 48, and the bench for pedal and torque at 40°.

## The implementer changes

1. Mechanism, one commit: the key, both rules, the sink key passed to `height_row` by its callers
   (the pedal line's `sink_max` and `step_hover_ped_limit` read the same); identity check against
   `36cb334dc`.
2. Values: `sink_speed_tol_mps` 0.2, rate 7.5, the two live keys.
3. Bench (`test_sa342_bench_lua.py`, both plants, cells 0.7 to 1.5, rates 7.5 and 10):
   - `test_a_stop_in_a_descent_keeps_the_slow_limits` loses its xfail (over under 0.3);
     hand-back bound stays under 4.0; stop within 26 s.
   - "50 m down" 6 s into a slowing from 150; "speed 60" in a descent; a speed-up in a descent
     (unchanged); level stops from 150, 100, 50 (unchanged to 0.1 s).
   - Level-off from 10 m/s at 100 and 150: undershoot under 1 m.
   - Descent to 50 m AGL toward ground rising 20 %, with "speed 0" on the way: clearance over 45 m.
   - Each rule alone fails a case.

## Verification

- **Identity:** `lua_recorder.py`, Mi-24P and Mi-8: 0 differing. Flight control tests only; full
  suites once the flight model is finished (user).
- **Flight** (500 to 100 m, over the sea): descent at 7.5 then 10 at 100 and 150 km/h: sink
  reached, lowest collective, highest rotor, undershoot; "speed 0" in each: sink at 50 km/h, time
  to the hover; "50 m down" during a slowing from 150.

## Risks

- Only 5 m/s at 100 km/h is flown in a descent; the two plants differ by 1.8 times.
- Rotor speed at low collective is not modelled. The flight tool trips on a fast rotor.
- Rule 2 reads the measured sink: a gust of sink while slowing holds the speed for its duration.

## Decisions Requiring User Input

**Answered** (U1 to U6, U8, U12 *"use firmer"*); the others run on their defaults:

- **U1** to **U6**, **U8**, as in `notes.md`.
- **U7. Default, asked at merge:** the profile stays on the branch until the flight model is finished.
- **U9 to U15.** Built as their defaults (`implementation.md`).
- **U16. The Mi-8's clearance on a 20 % rise from a low hover, and crests between grid rows?**
  Default: its own roadmap entry, not this branch.
- **U17. A Gazelle so heavy that the hover needs 93 % still cannot clear a steep rise ahead.**
  Default: accepted as that aircraft's limit; he is not made to stop in front of it.
- **U18. Descent at 7.5 or 10 m/s?** Default: 7.5 shipped, 10 after one flight shows the
  collective and rotor margins. Merging at 10 unflown is the user's call.
