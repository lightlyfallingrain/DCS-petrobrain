# BL-22 stage 3: Mode 1 for the Gazelle (plan)

DCS World video game add-on: the simulated SA342 Gazelle; no real hardware. Inputs: `notes.md`,
`implementation.md`, the brisk-start flight
(`aircraft-layer/research/2027-01-01-bl22-gazelle-mode1-brisk-start-flight.md`). Architect, on `5056224c4`.

## Goal

Petrovich flies the Gazelle, PA off, from the hover to 150 km/h. Mi-24P and Mi-8 fly
bit-identically: every addition is an optional `one_law` key. Out of scope: E9, seats, engine
failure, the hand-back.

**This increment, in build order:** (1) firm nose-up slowing; (2) a new speed order during the
start; (3) speed before climb when torque is short.

## Built and flown (details: `implementation.md`, the research notes)

One `"SA342"` profile for three types; torque line at 93.5 % with the lamp as backstop; PA off at
the take, on at every hand-back; the start out of the hover (`hover_out_accel_mps2` 1.7,
`run_out_accel_mps2` 3.0, `run_out_kmh`; `lead_speed_mps` 4.0). Flown: hover to 95 km/h in 17 s,
nose -17.4°, torque 93.1 %, pedal 0.63 of a stop read at 1.0, height within 2.5 m.

## 1. Slowing down

**Flown.** The slowing bound is `cap` x schedule; under 80 km/h `cap` blends to the top-level 1.4
and the schedule is 0.3 at the hover: 0.42 m/s² there whatever the live key says. At 2.4 live:
2.4 m/s² at 130 km/h (nose +11.2°, collective 0.17, torque 33 %, rotor 98.7 %, height within
2.5 m), 1.7 at 80, 0.9 at 40 (+5°), 0.6 under 25 (+2.5°).

**Change** (`speed_row`, beside the start's shape): optional `one_law.slow_run_accel_mps2`,
`slow_end_accel_mps2` and `slow_kmh = { k1, k2 }`. With all three the slowing bound is
`max(routine, shape)`, shape at the plan's speed: the end value up to k1, linear to the run value at
k2, held above. Jerk and snap stay scheduled: that is what keeps the entry into the hover smooth.
Where the ground holds the speed goal down (`step_references`), its pace then never makes the bound
gentler than this. So **routine and ground-held slowing share one bound**. Both levels join `ONE_LAW_KEYS`.

| Value | Set | Reason |
|---|---|---|
| `slow_run_accel_mps2` | 2.4, live 0.8 to 3.5 | The one flown value. g x tan 13.7°; the user's mirror (+15 to +20) is 2.6 to 3.5, stepped in flight (U12) |
| `slow_end_accel_mps2` | 1.7, live 0.5 to 3.0 | g x tan 10°, the mirror of the start |
| `slow_kmh` | 15, 30 | Plan speed; slowing, he is about 9 km/h above the plan, so about 25 to 40 flown |

**Expected:** 150 to the hover in about 22 s (flown 42 at 2.4 live, over 60 shipped), 50 to the
hover in about 10 s (20). Nose +13 to +14° from 100 km/h down to about 40 flown, +10° at about 25,
then falling to level over the last 6 s as the scheduled jerk (0.3 m/s³) releases it: the plan
starts that 16 km/h before the stop, so +10° is passed through, not held.

**Considered:**

- **Low collective, rotor:** 0.14 at lowest and rotor 98.7 to 100.1 % at 2.4 from 150 km/h. Above
  150 and above 2.4 nothing is flown; no law line guards a rotor overspeed.
- **End of the flare:** collective from about 0.45 to 0.75 and pedal to 0.5 within the last 6 s,
  0.1 /s of command against the 0.4 pace.
- **Vortex ring, balloon, backward flight:** height is held (2.5 m flown), the 4.5 m/s bound is
  untouched, the plan stops by its own stop distance. Bench bounds below.
- **Tail and view:** at +14° the tail is about 1.5 m lower and the ground ahead is hidden. No
  height rule (U13).

## 2. A new speed order during the start

**Design unchanged:** optional `one_law.speed_turn_jerk_mps3` 2.0 (`step_references`, where "the
plan's rate points away from its goal" already stops the clock's wait): while that holds, the speed
row's jerk is at least the value, its snap 1.37 x it. Live, 1.0 to 3.0.

**Against the flight:** the flown +38 km/h in 5.4 s is the predicted fault (trail 11 to 13, plan
easing at 0.8 m/s³); the nose followed at 5 °/s and he ended on 60 without undershoot. Revised
expectation, order acting at 51 km/h: plan at 63, level 1.9 s later near 76; **peak 77 to 80 km/h
(+27), 3.5 to 4 s after the order**, nose at its ordinary 6 °/s, height within 3 m.

**With (1):** past the peak the nose goes on up in one sweep to about +13°; hover about 14 s after
the peak. "Speed 60" at 50 peaks the same and returns with a short nose-up of about +9°, as flown.

## 3. Speed before climb

**Flown.** "Altitude 500", then "speed 100" from the hover: 15 s at 15 km/h, climbing 2.0 m/s at
93 % torque. Lift available equals the load, so the sharing (`ol_share` 1.0) takes the whole forward
acceleration; the climb rate costs the torque but is no acceleration, so it gives nothing.

**Change** (`slack_targets`, after the floor's early return): optional
`one_law.speed_first_climb_mps`. While a speed-up is wanted, the plan's speed is under
`best_climb_kmh` (120) and the height plan is climbing to a goal, the speed's slack is
`1 - clamp(w / value, 0, 1)`: climbing faster than the value, speed gives nothing, so the nose goes
down, the torque line holds the collective and the climb rate falls; at no climb the ordinary
sharing is back.

- **Value 1.0 m/s**, live 0.5 to 3.0: he keeps 0 to 1 m/s of climb while accelerating.
- **Never:** with the floor's or the ground's need binding (that row returns first), for a held
  height (no climb in progress) or in a descent.
- **Expected:** 60 km/h within 10 s of the order, then the climb at 5 m/s as torque frees.
- Independent of (1) and (2): it slips to its own increment if its bench shows hunting.

## Stages

(1), (2), (3) in that order, each: mechanism with identity check, then values and bench. Then the
flight, then turn bank 30 (`flight_control.py:150`, unflown above 20°).

## Verification

- **Identity, each mechanism commit:** `lua_recorder.py` against `5056224c4`, Mi-24P and Mi-8: 0
  differing. Flight control tests only; full suites once the flight model is finished (user).
- **Bench** (`test_sa342_bench_lua.py`, cells 0.7 to 1.5):
  - 150, 100 and 50 km/h to the hover: time, highest nose (at most +16°), height within 3 m,
    lowest speed over -2 km/h, lowest collective, torque at most 94.5 %, pedal under 0.85.
  - 150 to 100 and 100 to 60; 20 to 0 stays under +8°.
  - Ground bound under the speed flown: at least as firm as routine.
  - "Speed 0" at 50 km/h in the start: peak under 82 km/h, nose rate at most 6.5 °/s, one sweep
    without a nose overshoot over 1°; "speed 60" ends on 60; 150-then-100 at 120 km/h reported.
  - "Altitude 500" then "speed 100" from the hover, and the orders reversed: 60 km/h within 12 s,
    never sinking, no hunting (torque ripple under 1 %); the same at a hover needing 92 %; with an
    AGL goal of 10 m and rising ground ahead the climb is not given up.
  - The start, holds and turns: unchanged.
- **The next flight measures** (500 m AGL first):
  - 150, 100 and 50 to the hover at run 2.4, then 3.0: nose, lowest collective, rotor highest and
    lowest, height, torque and pedal at the end, lowest speed, the user's word on the nose size.
  - "Speed 0" and "speed 60" at 50 in the start: peak, time to peak, nose rate.
  - Climb then speed, and speed then climb, from the hover: time to 60 km/h, climb rate kept.
  - Then 50 m and 15 m AGL over flat ground: the start and the stop.

## Risks

- **Firm slowing above 150 km/h and above 2.4 is unflown;** the collective has little left.
- (2) leans on the nose bounds, not the plan, to shape the motion: the bench toy may flatter it.
- (3) changes the shared sharing for this profile; a climb rate near the value could hunt.

## Decisions Requiring User Input

**Answered** (U1 to U6, U8); the others run on their defaults:

- **U1** to **U6**, **U8**, as in `notes.md`: variant, PA, torque lamp, first profile, order, one
  model, PA on at every hand-back.
- **U7. Default, asked at merge:** the profile stays on the branch until the flight model is finished.
- **U9, U10.** Defaults flown: -10° at the hover; the brisk start at any height.
- **U11. How quickly must he stop a start?** Default: nose up at once at 6 °/s, peaking about
  27 km/h above within 4 s. Shorter needs a faster nose everywhere.
- **U12. Nose-up size when slowing?** Default +13 to +14° (2.4), +10° near the hover; stepped to
  3.0 (+17°) in flight.
- **U13. Firm slowing at any height?** Default: yes; flown at 500, 50, then 15 m.
- **U14. Speed before climb below 120 km/h, keeping up to 1 m/s of climb?** Default: yes.
