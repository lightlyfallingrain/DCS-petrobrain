# BL-22: review of firm slowing, quick turn-round, speed before climb

DCS World video game add-on. **Role:** reviewer. **Revision:** `a361fe729`.

| Flight | Verdict |
|---|---|
| 500 m, run 2.4, then 3.0, then 3.5 | **APPROVED**, stepwise |
| 50 m, 15 m | **NOT YET**: after R1 and a clean 500 m flight, flat ground only |
| Rising ground, merge | **NEEDS REVISION**: R2, R3 |

## Required

**R1. A late answer to the recovery order kills the watch** (`flight_test.py`, `GoalWatch._on_trip`).
`TimeoutError` is not caught: no "take the controls". Reproduced. *Outcome:* the warning appears. B1 is fixed.

**R2. The brisk start flies into rising ground: not old.** "Speed 100" from a hover, ground
rising 20 % from 60 m ahead, lowest clearance:

| From | Before the brisk start, `7c2d1c505` | Now |
|---|---|---|
| 15 m | 8.8 | **-6.7** |
| 50 m | 39 | 26 |

Without the start values today's law is safe too.
*Outcome:* clearance as before.

**R3. Speed before climb can give away clearance.** Under a sea-level goal above
the ridge no climb counts as the ground's. From 15 m, goal 60 m, 30 % rise at 150 m: lowest 8.5 m, 15
without the rule. *Outcome:* it counts under any goal.

## Answers

- **Departures (2), (3):** right, each caught by its tests. Goal changes and hover entry: never beyond
  -2 km/h. (3) is incomplete: R3.
- **Hunting:** none at three torque lags.
- **Xfails:** acceptable: a lift cell 1.5 times too large; little torque left at 92 %.
- **Refit against the trace,** 150 to hover: speed within 3 km/h, height 0.3 m. Flattering: lowest
  collective 0.19 (flown 0.14). The stuck climb is not reproduced: (3)'s
  gain is unproven.
- **Collective:** reaches its stop at normal load, run 2.4, if 50 m down is ordered 3 s into the slowing.
- **Flare:** rotor flown 98.7 to 100.1 %; at its end torque to 5 % over the hover's, pedal 0.61.
- **Mi-24P, Mi-8:** identical in 8 flights of my own.
- **Mutations:** 6 of 9 caught; not the ground-held pace, end value 1.7, raised sea-level goal.

## Conditions

**500 m**

- No descent order until he is under 50 km/h.
- Climb-then-speed needs `--brisk`: the normal watch trips at 90 %.
- Next step only if: collective at least 0.10, rotor under 101 %, height within 3 m, no trip.
  3.5 gains only 0.5 s.

**50 m, then 15 m**

- R1 fixed. At 500 m: height lost under 2 m, torque under 93.5 %, no trip, for start and stop.
- Level ground or sea, 1 km clear ahead: 10 % halves 15 m.
- `--floor 0`, and `--brisk` for the stops too: else no height guard, and 90 % may trip in the hover.
- Run 2.4, or 3.0 if flown clean. No height orders while slowing.

## Limits

No ground effect or rotor flare in the bench.
