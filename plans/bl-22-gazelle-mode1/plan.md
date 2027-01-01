# BL-22 stage 3: Mode 1 for the Gazelle (plan)

DCS World video game add-on: the simulated SA342 Gazelle; no real hardware. Inputs: `notes.md`,
`implementation.md`, `review.md`, the flights in `aircraft-layer/research/`. Architect, on
`02affa784`.

## Goal

Petrovich flies the Gazelle, PA off, from the hover to 150 km/h. Mi-24P and Mi-8 fly
bit-identically: every addition is an optional `one_law` key. Out of scope: E9, seats, engine failure.

**This increment (review R6; deferred by the user until flights show the need):** taken or blown above his stall line he must slow into his envelope by
himself and hold height meanwhile.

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

## Descent (built, flown; details `implementation.md`, `review.md`)

`sink_speed_tol_mps` 0.2 switches on two rules: the sink is bounded by the speed he is going to, and
a slowing waits for the sink. `routine_descent_rate_mps` 7.5, live to 10 (U18; review R5 before 10
is the default: one speed for both rules, with a wind test). Break bank stays 30: at 40 its roll-in
comes within 3° of the 45° hand-back.

## R6: cause

- **The line that wins.** `collective_rates` takes the lowest line. `line_stall` is
  `clamp(k_stall * (line - IAS), -c_pace, +c_pace)`, `k_stall` 0.02, pace 0.4/s, line = stall value
  less 20 km/h = **190 km/h**. Above 190 it is negative: the collective must come down, 0.2/s at
  200 km/h, with no lower end. It reaches zero in 4 s.
- **The slowing is starved.** A line asking the collective down puts "lift available" under the
  lift flown, so the sharing gives the speed's share away (traced: `lim_reason` stall, share 1.0,
  wanted deceleration 0). The goal is already bounded to 180; the plan cannot follow it. Nothing
  ends the state: he keeps the speed by sinking.
- **The value is not measured.** `RETREATING_BLADE_STALL_IAS_KMH_BY_TYPE["SA342"]` 210 is "derived":
  placed so the line sits 10 km/h over the top speed, "not flown". The top speed 180 is "just above
  the fastest trim flown (177)"; the probe flew no faster. The manual: armed M 180 to 200 km/h,
  VNE 280. Whether the module has blade stall at all is unmeasured.
- **Same law, other types (read, not benched):** the Mi-8's table comment records the runaway above
  its line (230); its goals are bounded 10 km/h under it, a take above it is not (U20).

## R6: design

One optional key, `one_law.stall_line_floor` (SA342 **0.2** /s; live 0 to 0.4): in
`collective_rates` the stall line is never under it. 0.2 is the line's own value at the top speed:
the line closes as he nears 180 and never closes further. It still slows a raise; it never asks the
collective down. "Lift available" then stays above the lift flown, so the slowing keeps its share
and the existing goal bound brings him to 180. No new state, no take refused.

Rejected:

- **Raise the stall value only:** moves the cliff (value 280: a take at 250 holds, at 265 sinks to
  the ground).
- **Slowing keeps its share, line unchanged:** he slows, but the collective still goes to zero: 27
  to 84 m lost.
- **Floor 0:** he never slows (lift still reads short).
- **Refuse the take above a speed:** no answer to a gust in cruise.

## R6: verified (scratch copy of the law; pessimistic and flown plants agree to 0.1 m)

| Case, no order unless named | Today | Floor 0.2 |
|---|---|---|
| Taken at 200, from 300 / 50 / 15 m | ground, sink 7.7 m/s | lowest 299.9 / 49.9 / 14.9 m; 180 after 6.0 s, nose +4° |
| Taken at 220 / 250 / 280 / 300, 15 m | ground | 14.9 / 14.8 / 14.8 / 14.8 m; 180 after 7.8 / 10.8 / 13.6 / 15.5 s; nose to +12.8° |
| Headwind 16 / 25 m/s, 150 km/h over ground | ground | 15.0 m; 180 after 6.9 / 9.9 s |
| **Cruise at 180, gust +16 / +25 m/s in 1 s** | **ground** | 15.0 / 14.9 m; nose +15.6 / +20.7° |
| Taken at 192, pessimistic plant, 50 / 15 m | ground within 40 s | 49.9 / 14.9 m |
| "Speed 0" from 250 at 50 m | | 49.8 m |
| "Down to 15 m" from 250 at 300 m | | levels at 15.2 m |
| 20 % rise 300 m ahead, 15 m, taken at 200 / 220 | ground | 13.9 / 8.8 m |

- Floor 0.1: the last row 8.4 / -8.1 m; 0.4 (line off): 13.8 / 13.7 m.
- **Identity:** no step differs while IAS is at or under 180. Stop from 180, 150 to 180, turn at
  175: identical. A climb order at 180 passes 180.8 km/h and differs in the second decimal.

## The implementer changes

1. The key in `collective_rates`; `stall_line_floor = { 0.0, 0.4 }` in `ONE_LAW_KEYS` (key count
   test); SA342 value 0.2; identity check for Mi-24P and Mi-8.
2. Bench, both plants: every row above (lowest within 1 m of the taken height; rising ground
   over 8 m; no hand-back); without the key the 200 km/h take sinks; the three identical
   manoeuvres stay identical.

## Measurement that decides the stall value (hand-flown, recorder running)

Calm air, 500 m or higher, the probe's loadout. Level and steady (speed within 5 km/h, climb
within 1 m/s) for **20 s each at 180, 200, 220, 240 km/h**, then the fastest level speed at 93 %
torque; if reached easily, a shallow dive held 10 s at 260 and 280 (VNE). Fields: IAS, climb
rate, nose, bank, collective, cyclic pitch and roll, pedals, torque, rotor rpm, load factor; and
his words on shaking or a roll he did not ask for.

- Cyclic margin over 0.2 and no uncommanded roll or nose-up at every speed: no blade stall in
  reach; the stall value goes to VNE and the top speed may follow the fastest level trim.
- Otherwise the stall value becomes the speed where it begins. The floor stays either way.

## Verification

- `lua_recorder.py`, Mi-24P and Mi-8: 0 differing. Flight control tests only; full suites once
  the flight model is finished (user).
- Flight, after the measurement: hand over at 200 and 220 km/h at 300 m: height kept, 180 reached.

## Risks

- The toy plant above 180 km/h is extrapolated; nose +13 to +21° and the rotor in such a flare
  are unflown. Hand-back stands at nose 30°.
- If the module has blade stall under 190, slowing is his only answer to it.
- Descent: rotor speed at low collective is not modelled; a gust of sink while slowing holds the
  speed.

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
- **U19. The fast level measurement: before merge, or after?** Default: the fix merges on the
  bench; the measurement follows and only moves values.
- **U20. Mi-8 and Mi-24P taken above their own stall lines (230, 315 km/h).** Default: their own
  roadmap entry; they stay bit-identical here.
