# BL-B154 card 4 flight: the rest of Stages 1 and 2 (2026-12-06)

DCS World video game add-on: the simulated Mi-24P. Flown through the debug API by the main loop; the user in the
cockpit. Code: `feature/bl-b154-one-law`, root detached at `34494f00` (same code as the tip `31fb46a7`; export
`2026-12-05c`). Mission over the sea, 500 m AGL = MSL, calm air, SAU off, `MAX_TURN_BANK_DEG` 30. Recorder session
`b154-card4` (repo root `docs/acceptance/logs-2026-12-06/b154-card4/`, git-ignored), one mission, t 0 to about
1300 s. Each goal sent with `--wait`, then held 45 s.

## The user's words, verbatim

- *"Seat change has no effect unless coupled with Mode 2 change."* (before the card; seat change dropped)
- *"Is my activity needed for card 4?"* ... *"Skip takes, test them later. Take control."*
- *"stop flight. And in future, automatically stop flight when done with a card. If there's something more to
  fly-test, I can always start a new mission for it."*

**Not flown (user's call):** the takes at 150 and 250 km/h and in a 20° bank (they need the user to fly the state
first). Stage 1's card still owes them.

## Readings

| Item | Result |
|---|---|
| 150 km/h, 30 deg and 90 deg turns each way | **nose settles about 4 deg short of the goal heading** (hdg 96 for 100, 126 for 130, 186 for 190); the steered heading is on the goal |
| 150 km/h, 500 -> 600 -> 500 m | 0.16 / 0.30 m past, 0.49 / 0.62 m back, inside 2 m by 20.4 / 20.2 s; collective lowest -0.67 |
| 150 -> 250 km/h (twice) | 1.48 / 1.50 km/h past; lowest nose -8.9 / -9.0 deg; **three nose reversals over 2 deg** each time (an early nod: -7.0 at 4 s, about -5 at 8 s, -6.5 at 12 s, then smooth to -8.9 and back to the level -4.5) |
| 250 -> 150 km/h | 1.70 km/h past, 0.12 back, one reversal |
| 250 km/h, 500 -> 800 m | collective-limited at 7.14 m/s; height clock down to 0.72; 1.35 m past, 0.00 back; inside 2 m by 50.8 s (a plan drawn for 7.14 m/s: 48.9 s, +1.9 s) |
| 250 km/h, 800 -> 500 m (the lowering) | 1.07 m past, 0.18 back, 44.2 s; collective lowest -0.50; loss fit 0.83 |
| 250 -> 200 km/h | 1.99 km/h past, 0.21 back, one reversal |
| Level-off out of an 8 m/s climb, 200 km/h (650 m commanded at 619 m, climbing 7.97 m/s) | peak 651.1 m (1.1 m past), back to 649.8 m; inside 2 m from 6.1 s; nose -3.6..-1.5 deg |
| 200 km/h, 650 -> 500 m | 0.56 m past, 0.45 back, 25.5 s |

## The 150 km/h heading fault (main loop, from the trace and the code)

At 150 km/h the aircraft rests at 7.3 deg of sideslip (`aoss` 6.96 to 7.33 at every hold), ball 0.03. The steered
heading (D4-2) is nose + sideslip - sideslip at rest; the sideslip at rest (`ol_beta_rest`) sits at exactly 3.0, the
bound `beta_rest_max_deg = 3.0` (`flight_profile.lua`, sized from 200 km/h's measured 1.9 to 2.0 deg and 250 km/h's
-0.5 to 0). So 4.3 deg is left over and the nose stops that far short while the steered heading is on the goal.
At 250 km/h `ol_beta_rest` learnt -0.04 and the nose is on the goal. Not settable in flight (not an in-flight key).
A fixed bound of the kind the user warned against (*"a fixed limit like this will sometimes be appropriate and
sometimes cause unwanted behaviour"*, 2026-12-05).

## Verdict

- Met: height changes at 150 and 250 km/h, the lowering at 250 km/h, the level-off out of a full climb, speed
  changes' past/back figures.
- **Not met:** heading at 150 km/h (nose 4 deg short); the 150 -> 250 km/h speed-up's nose reverses three times
  (U79: at most once). 200 -> 250 km/h did not nod on cards 2 and 3.
- Owed: the three takes.
