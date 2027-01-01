# BL-22: review of faster descent, safe stop, slowing 3.0, bank 30

DCS World video game add-on. **Role:** reviewer. **Revision:** `497622668` (since `6795b9103`).

| Item | Verdict |
|---|---|
| Descent 7.5 m/s | **APPROVED** to fly, wind included |
| Descent 10 m/s | **Trial only**: calm air, 500 m, from 100 km/h or more; not as default (R5) |
| Turns, bank 30, 500 m | **APPROVED** |
| Turns, bank 30, 15 m | **APPROVED** after a clean 500 m turn |
| Merge | **NEEDS REVISION**: R6, R7, then the gates below |

## Findings

- **R4: resolved** in plan and record.
- **R5, required before 10 is the default.** The hold compares airspeed, the limit reads the lower of
  ground speed and airspeed. "Speed 0" at 10 m/s into a 12 m/s headwind from 80 km/h: sink at
  50 km/h 4.6 (pessimistic plant 5.4), up to 2.4 over; the flight tool trips at 4.0. No hand-back.
  At 7.5, wind to 16 m/s: at most 0.21 over.
  *Outcome:* one speed for both, with a wind test.
- **R6, required before merge; older.** Above about 195 km/h airspeed the stall line drives the
  collective to zero and the slowing never starts. Taken at 200 km/h, calm, no order: he sinks
  8 m/s; from 300 m to the ground, from 50 m to 4 m. Same on the flown law. This is the 16 m/s wind
  case (208 km/h airspeed), same with the rules off. 192 km/h is fine.
  *Outcome:* fix, or record as a limit the user accepts: no hand-over above 190 km/h.
- **R7, required before merge: record.** `implementation.md`: overshoot "up to 5.7°" is level flight
  only; turning left in a stop from 150 gives 10°. The headwind figure at 10 is 2.4, not 1.3.
  "Body-layer untouched" is wrong for this range.

## Settled

- **Rules:** nothing carries over between steps. No permanent hold: climb order, take in a 7 m/s sink,
  rising ground end as ordered. Rules off at 7.5: hand-backs in wind.
- **Hover needing 100 to 110 % torque:** slows to 6 to 13 km/h and keeps sinking; the flown law handed
  back.
- **Pedals short, 60 km/h held:** same on the flown law.
- **Plan's own sink in rule 2:** removing it fails no test and changes stops by 0.12 s. Test or drop,
  optional.
- **Turns:** level, torque 76 %, pedal 0.46, height within 1 m. At 15 m: 93.5 %, 0.89, lowest 13.8 m.
- **mypy:** 34 errors with imported files, identical at `6795b9103` and here.
- **Identity:** Mi-24P, Mi-8 against `36cb334dc`; Gazelle level stops, start, orders in the start, turn
  against `d3868701c` at equal settings: identical.

## Before merge

Clean flight; R6, R7; user's word on U7, U16 to U18; full suites and DoD at the final tip.

## Limits

Own bench, 87 descent and 76 body-layer tests. Rotor speed is not modelled: 7.5 leaves collective 0.10
(zero on the pessimistic plant): watch the rotor.
