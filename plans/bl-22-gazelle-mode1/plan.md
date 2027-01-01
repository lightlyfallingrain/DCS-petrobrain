# BL-22 stage 3: Mode 1 for the Gazelle (plan)

DCS World video game add-on: the simulated SA342 Gazelle; no real hardware. Inputs: `notes.md`,
`implementation.md`, `review.md`, the flights in `aircraft-layer/research/`. Architect, on
`6162199cc`.

## Goal

Petrovich flies the Gazelle, PA off, from the hover to 150 km/h. Mi-24P and Mi-8 fly
bit-identically: every addition is an optional `one_law` key. Out of scope: E9, seats, engine failure.

**This increment:** short of torque he must not creep into rising ground; the look-ahead value; the
slowing's end value.

## Built (details: `implementation.md`, the code)

- One `"SA342"` profile for three types; torque line at 93.5 %; PA off at the take, on at every
  hand-back; the start out of the hover (1.7, then 3.0 m/s², flown).
- Benched, not flown: firm slowing (2.4); the quick turn-round on a new speed order (2.0 m/s³);
  speed before climb (1.0 m/s).
- **Rising ground (R2, R3):** two causes, neither new, both hidden by the old slow start. Every
  ground reading took the speed flown as the speed he will have, and the ground never held a goal
  under `best_climb_kmh` 120. Built: `ground_speed_ahead_s` 12 (the ground is read at the speed the
  plan's acceleration gives that much later, at most the commanded one), `best_climb_kmh` 70, and
  the ground's own climb counted under any height goal. At normal torque the start keeps at least
  the clearance of the slow start, less 3 m for a rise that begins within 20 m.

## 1. The hang short of torque

**Cause (bench, hover needing 92 %, 15 m, "speed 100", 30 % rise from 60 m).** The look-ahead reads
the plan's acceleration. Short of torque he does not follow the plan: its clock waits
(`wait.spd` near 0) while its rate stays positive. So the ground is read at 100 km/h, its need
takes all the lift, speed gets none, and he stays at 13 km/h where the ground's need stays. At
13 km/h the 30 % slope rises 1.1 m/s, more than 1.5 % of torque climbs.

**Change** (`step_ground`, one factor): the look-ahead uses the acceleration the law actually asks,
the plan's rate x its clock of the step before, as `step_wanted` does (`a_plan`). While he keeps up
with the plan nothing changes; when he falls behind, the reading returns toward the speed flown,
the need falls, the lift goes to speed, and translational lift then gives him the climb. The clock
is continuous, so nothing switches. Keep the clock in the state under its own name, not the trace
field.

**Verified** (bench, built law, the key driven per step with the clock; lowest clearance m, and
time to 60 km/h):

| Hover needs | Ground, from 15 m | 12 | 8 | **12 x clock** | no start |
|---|---|---|---|---|---|
| 92 % | 25 % from 60 m | 14.7, 67 s | 14.7, 22 s | **14.7, 19 s** | -14.9 |
| 92 % | 30 % | -15.4, hangs | 14.7, 32 s | **14.7, 22 s** | -52 |
| 92 % | 35 % | -33, hangs | 9.8, 54 s | **8.2, 22 s** | -100 |
| 92 % | 20 % | 14.7, 24 s | 14.7, 18 s | **14.3, 17 s** | |
| 92 % | 20 % to a 30 m ridge | 5.9 | 5.4 | **5.1** | 7.5 |
| 92 % | 30 % from 150 m to 45 m | 7.8 | 8.1 | **8.1** | |
| 93 % | 20 % | -16, hangs | 10.1, 51 s | **4.2, 62 s** | |
| 93 % | 30 % | -49, hangs | -49, hangs | **-5.1, 57 s** | |
| 87.5 % | 20 % from 60 / 20 m | 14.9 / 12.2 | 14.6 / 13.3 | **14.6 / 11.8** | 8.8 / 14.9 |
| 87.5 % | 35 % | 14.9 | 14.9 | **14.9** | -27 |
| 87.5 % | 30 m / 45 m ridge | 8.2 / 7.5 | 6.0 / 7.5 | **7.5 / 7.5** | 7.3 / 4.6 |

**Not a stop in front of the slope.** That needs to know what he can climb, which the law does not
know before trying; gaining speed is what frees the climb, and it is enough at 92 %.

**Accepted limits, until a later increment:**

- **A hover needing 93 % or more:** a 30 % rise from 60 m still reaches him (-5.1 m), and from
  10 to 35 m ahead even 10 % does (R4): he hangs near 9 km/h, under the 11 km/h at which ground is
  read. Restriction: over 92.5 % no start toward any rising ground within 300 m. (Over 93.5 % he does not start at all.)
- **The 30 m ridge at 92 %:** 5.1 m against 7.5 without the start. A crest between the grid's 200 m
  rows costs half the height either way; older, the Mi-8's entry (U16) covers the same ground code.

## 2. Look-ahead: 12, with the clock

- 8 alone also ends the hang at 92 %, but not at 93 %, and leaves the 30 m ridge at 6.0 m at
  normal torque, under the slow start's 7.3. 12 x clock gives 7.5 there.
- 12's cost in time was the hang's milder form: with the clock, 60 km/h toward a 25 % rise at 92 %
  comes after 19 s (12: 67, 8: 22). At normal torque 12 and 12 x clock differ by at most 0.4 m
  and 0.4 s, except the 30 m ridge (8.2 to 7.5) and 35 % (60 km/h 6 s sooner).

## 3. `slow_end_accel_mps2`: keep, as the softening lever only

The scheduled jerk (0.3 m/s³ at the hover) shapes the end, so the value acts only under about 1.2
(implementer). Kept at 1.7 with `slow_kmh`: lowering it in flight is the one live way to soften the
end of a flare near the ground. Raising it does nothing: say so at the key, in the profile's
comment and on the flight card; its live range becomes 0.5 to 1.7. A firmer end would need the
slowing's jerk unscheduled: not proposed, no flight asks for it.

## The implementer changes

1. `step_ground`: look-ahead = key x plan rate x the clock of the step before (stored field);
   identity check against `6162199cc`.
2. Bench (`test_sa342_bench_lua.py`): the two `_HANGS` xfails become plain cases (30 %: over 10 m;
   35 %: over 5 m, 60 km/h within 30 s); the 92 % ridge stays a strict xfail at 5.1; add 93 % as
   strict xfails with the numbers above; 25 % at 92 %: 60 km/h within 25 s; the normal-torque table
   and the flat start unchanged within 0.5 m and 0.5 s.
3. `slow_end_accel_mps2`: range 0.5 to 1.7 in `ONE_LAW_KEYS`, comments; its test catches 0.5 (done).
4. `implementation.md`: the limits above in place of the misses.

## Verification

- **Identity, the mechanism commit:** `lua_recorder.py`, Mi-24P and Mi-8: 0 differing. Flight
  control tests only; full suites once the flight model is finished (user).
- **Flights:** 500 m card of `review.md`; then 50 m and 15 m over flat ground or sea; then rising
  ground from 50 m: lowest clearance, speed held on the slope, torque, `ol_wait_spd`.
- **Still to measure in flight:** slowing at 2.4 then 3.0 (nose, lowest collective, rotor); the
  stop order at 50 km/h in the start; climb then speed.

## Risks

- All of it is the bench's plant: the climb at full torque is fitted to one flown climb, and the
  torque a loaded hover needs is a guess.
- The look-ahead now follows the clock: a clock that flutters would move the ground's need with it.
  Not seen on the bench (no case changed by more than 0.7 m at normal torque).
- Over rising ground the start is half as quick, and he may slow a cruise to 70 km/h.
- Firm slowing is unflown; no law line guards a rotor overspeed.

## Decisions Requiring User Input

**Answered** (U1 to U6, U8); the others run on their defaults:

- **U1** to **U6**, **U8**, as in `notes.md`.
- **U7. Default, asked at merge:** the profile stays on the branch until the flight model is finished.
- **U9 to U15.** Built as their defaults (`implementation.md`).
- **U16. The Mi-8's clearance on a 20 % rise from a low hover, and crests between grid rows?**
  Default: its own roadmap entry, not this branch.
- **U17. A Gazelle so heavy that the hover needs 93 % still cannot clear a steep rise ahead.**
  Default: accepted as that aircraft's limit; he is not made to stop in front of it.
