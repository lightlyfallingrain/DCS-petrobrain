# BL-22 stage 3: Mode 1 for the Gazelle (plan)

DCS World video game add-on: the simulated SA342 Gazelle; no real hardware. Inputs: `notes.md`,
`implementation.md`, `review.md` (R2, R3), the flights in `aircraft-layer/research/`. Architect, on
`2c54713fd`.

## Goal

Petrovich flies the Gazelle, PA off, from the hover to 150 km/h. Mi-24P and Mi-8 fly
bit-identically: every addition is an optional `one_law` key. Out of scope: E9, seats, engine failure.

**This increment:** the brisk start and speed-before-climb keep their clearance over rising ground
(R2, R3), with the start over flat ground unchanged.

## Built (details: `implementation.md`, the code)

One `"SA342"` profile for three types; torque line at 93.5 %; PA off at the take, on at every
hand-back; the start out of the hover (1.7, then 3.0 m/s², flown); firm slowing (2.4, end 1.7); the
quick turn-round on a new speed order (2.0 m/s³); speed before climb (1.0 m/s). The last three are
benched, not flown.

## R2: the start into rising ground

### Cause (bench, 15 m hover, "speed 100", 20 % rise from 60 m; reviewer's -6.7 m reproduced)

| t s | Speed km/h | Nose | Clearance m | Ground's need m/s² | Speed goal flown |
|---|---|---|---|---|---|
| 9.3 | 45 | -15° | 15.2 | 0.31 | 100 |
| 10.3 (slope foot) | 55 | -17° | 15.2 | 0.54 | 100 |
| 12.4 | 75 | -11° | 8.9 | 1.28, binds first here | 114 |
| 14.4 | 84 | -4° | 3.2 | 1.29 | 120 |
| 24 | 111 | | -6.7 | 2.9 | 120 |

1. **Every ground reading takes the speed flown as the speed he will have** (`g.v` in
   `step_ground`: the ground line, `need_ahead`, `speed_allowed`, `ground_climb`). True at the old
   0.5 m/s²; at 3 m/s² he reaches a point 200 m ahead in about 8 s where the law counts 15. So
   the need stays small until he is on the slope, nose at -17° and torque at the line.
2. **The ground never holds the goal under `best_climb_kmh` 120 and lifts a lower goal toward it**
   (`speed_for_ground`, `speed_lift`). "100" is flown as 120, where 20 % needs 6.7 m/s of climb
   and he has 5 to 7 at full torque: the ground outclimbs him for 20 s.

Neither is new; the old start hid both (31 km/h at the slope foot).

### Verified (same bench, lowest clearance from 15 m; driver patches, no code changed)

| Ground ahead | Now | No start values | Look-ahead 8 s alone | **Both changes** |
|---|---|---|---|---|
| 20 % from 60 m | -6.7 | 8.8 | 1.1 | **14.9** |
| 20 % from 20 m | -4.9 | 14.9 | 0.6 | **12.2** |
| 20 % from 150 m | 1.3 | 9.3 | | **14.9** * |
| 10 % from 60 m | 7.8 | 12.5 | | **14.9** * |
| 35 % from 60 m | -47 | -1.0 | | **14.9** *, held at 70 km/h |
| 20 % from 60 m up to a 30 m plateau | -6.0 | 7.3 | 4.0 | **8.2** |
| 30 % from 150 m up to 45 m | -7.1 | 4.6 | 3.3 | **7.5** |
| Flat | 14.7, 100 km/h in 15.8 s | | | **the same to 0.1** |

\* run with 8 s, not 12. So were: from 50 m 44.8 to 49.9 (now 26.5, before 39.2); cells 0.7 and 1.5
and a hover at 92 %, within 0.5 m. Limit 70 alone: 4.1. On the slope 100 km/h takes 25 to 34 s.

### Design

- **`one_law.ground_speed_ahead_s` 12** (optional; `step_ground`, about 5 lines): `g.v` is the
  speed flown or, if higher, that plus the key x the plan's acceleration, at most the commanded
  speed. So while he speeds up the ground is read at the speed he is going to. The
  `terrain_min_speed_mps` gate stays on the speed flown (reading from the first metre gained
  nothing). Live, 0 to 20; 8 gives 13.2 to 14.5 on the slopes but 6.0 at the plateau.
- **`best_climb_kmh` 70** (value; live range widened to 60 to 150): the ground may slow a goal down
  to 70 and lifts a slow one only to 70. 90 fails at 35 % (-23 m); 60 and 70 differ by 0.1 at
  20 %. Its other readers: the ground's climb bound is then fully open at every speed
  (`climb_open`, foot 100), and speed-before-climb acts under 70 instead of 120.

**Not covered:** a rise that starts within 20 m of a 15 m hover still costs 2.8 m against the slow
start, since nothing is read under 11 km/h. A crest between the grid's 200 m rows costs half the
height with or without the start: older, not designed here.

## R3: speed before climb under any goal

**Cause:** `climb_ground_mps` (`step_references`) is the ground line's own rate for an AGL goal
and everything only for a sea-level goal the ground has raised; a sea-level goal above the ridge
gives 0, so the rule counts the whole climb as ordered. Bench, 15 m, goal 60 m, 30 % from 150 m up
to 45 / 55 m: 10.4 / 9.0 with the rule, 15.0 without.

**Change** (2 lines): `climb_ground_mps` is at least the climb the ground asks at his real height
over every point ahead, the `ask` that `step_references` already computes for the speed's lift,
kept in the state; 0 when it is not computed. Only the rule reads it. Emulated: 15.0 / 14.6. With
R2's changes the case no longer shows (15.0 either way), so its bench case runs with
`ground_speed_ahead_s` off.

## Mi-8: not the start's fault, but poor over the same ground

Bench, Mi-8 profile, same ground, lowest clearance with its 2.2 start / without:

| From | 20 % from 60 m | 10 % from 60 m | 20 % from 150 m |
|---|---|---|---|
| 15 m | 0.8 / 1.4 | 8.1 / 10.2 | 8.5 / 2.9 |
| 50 m | 34.0 / 30.8 | 38.8 / 43.8 | 41.0 / 35.8 |

The start moves it 2 to 6 m either way. Both fly the goal as 120 km/h and lose nearly all of 15 m
on 20 %: cause 2. Reported, not changed.

## Stages

R2 mechanism with identity check, its values and bench; R3 with its bench; then the flights: 500 m,
50 m and 15 m over flat ground or sea, then rising ground.

## Verification

- **Identity, each mechanism commit:** `lua_recorder.py` against `2c54713fd`, Mi-24P and Mi-8: 0
  differing. Flight control tests only; full suites once the flight model is finished (user).
- **Bench** (`test_sa342_bench_lua.py`, cells 0.7 to 1.5):
  - The table above, from 15 and 50 m: each at least the no-start clearance, less 3 m for the rise
    from 20 m; never under 10 m from 15 on a plain slope; the 35 % slope held at 70 km/h.
  - Flat ground: the start's existing cases unchanged to 0.1.
  - 100 to 150 km/h toward a slope 300 m ahead: reported.
  - Speed before climb, stuck case: 60 km/h still within 12 s with the limit at 70.
  - R3's case with `ground_speed_ahead_s` off; the same under an AGL goal.
  - **Uncaught mutations, one case each:** the ground-held slowing pace (a ground bound under the
    speed flown slows at the firm value, not the routine one); `slow_end_accel_mps2` 1.7 (40 km/h
    to the hover: nose and time both move with it); a sea-level goal raised by the ground (goal
    under the ridge: its climb is the ground's, the rule gives nothing away).
- **The next flight measures:** the 500 m card of `review.md`; for this increment, over real rising
  ground from 50 m: lowest clearance, speed held on the slope, torque (U15).

## Risks

- All of it is the bench's plant: climb at full torque (5 to 7 m/s) is fitted to one flown climb.
- `best_climb_kmh` 70 has four readers; the climb-then-speed cases may move.
- Over rising ground the start is half as quick, and he may slow a cruise to 70 km/h.
- Firm slowing is unflown; no law line guards a rotor overspeed.

## Decisions Requiring User Input

**Answered** (U1 to U6, U8); the others run on their defaults:

- **U1** to **U6**, **U8**, as in `notes.md`.
- **U7. Default, asked at merge:** the profile stays on the branch until the flight model is finished.
- **U9 to U14.** Built as their defaults (`implementation.md`).
- **U15. Over rising ground, may he hold the speed down to 70 km/h (was 120) and start more
  gently?** Default: yes. Clearance ranks above the ordered speed.
- **U16. The Mi-8's clearance on a 20 % rise from a low hover?** Default: its own entry on the
  roadmap, not this branch.
