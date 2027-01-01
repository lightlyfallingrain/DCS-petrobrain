# BL-22: re-review of firm slowing, rising ground, the look-ahead's clock

DCS World video game add-on. **Role:** reviewer. **Revision:** `6795b9103`.

| Flight | Verdict |
|---|---|
| 500 m, run 2.4, then 3.0 (3.5 optional) | **APPROVED**; install it |
| 50 m | **APPROVED** after a clean 500 m flight, conditions below |
| 15 m | **APPROVED** after a clean 50 m flight, same conditions |
| Merge | R4 first; nothing blocks the next flight |

## Findings

- **R1, R2, R3: resolved** by my own reproductions.
- **R4, required before rising ground or merge: the restriction for a heavy aircraft is unsound.** Hover
  needing 93 %, "speed 100" from 15 m, rise from 10 to 35 m ahead: he hangs at 9 km/h, under the speed
  at which ground is read, and creeps into it. 10 % slope: -1.9 m after 80 s; 5 %: 6.8 m and
  falling. Older.
  *Outcome:* plan and record say: over 92.5 %, no start toward any rising ground within 300 m; "no
  hang" corrected.

## Answers

- **Rising ground off the plan's table** (8 to 100 m high, 5 to 30 %, 20 to 250 m ahead): at most 0.4 m
  under the slow start. A 50 % step to 40 m still hits from 8 m (-4 m; slow start -8).
- **Met in a turn, cruising at 70 to 150 km/h, or slowing:** never lower than before. 30 % from cruise:
  15 m kept.
- **`best_climb_kmh` 70:** readers right. Over flat ground only climb with speed differs, slightly; no height
  lost.
- **The clock:** absent only at the take, where the look-ahead is 0. No flutter, orders changed every 3 s
  included.
- **New, minor:** starting toward falling ground he sinks before the crest: 1.1 m from 15, 3.3 m
  from 50.
- **Near-rise xfails:** accept both.
- **Torque ripple:** older, 1 Hz, nose still. Harmless.
- **Mi-24P, Mi-8:** identical in 8 flights of my own.
- **Mutations:** 6 of 6 caught.

## Conditions

**500 m**

- No descent order until he is under 50 km/h.
- Climb-then-speed needs `--brisk`: the normal watch trips at 90 %.
- 3.0 only if at 2.4: collective at least 0.10, rotor under 101 %, height within 3 m, no trip.
- Note the hover's torque: over 91 %, no low flight.

**50 m, then 15 m**

- At 500 m: height lost under 2 m, torque under 93.5 %, no trip, for start and stop.
- Level ground or sea, 1 km clear ahead. `--floor 0`, and `--brisk` for the stops too: else no height guard.
- Run 2.4, or 3.0 if flown clean. No height orders while slowing.

**Then rising ground:** from 50 m, at most 20 %, starting over 60 m ahead.

## Optional

`say` reads the said count before sending: a hang there still loses the recovery order, now with a
warning.

## Limits

No ground effect or rotor flare in the bench.
