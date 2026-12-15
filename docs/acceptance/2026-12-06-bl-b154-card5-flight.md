# BL-B154 card 5 flight: amendment 7 and the takes (2026-12-06)

DCS World video game add-on: the simulated Mi-24P. Flown through the debug API by the main loop; the user flew the
take states. Code: `feature/bl-b154-one-law` at `0280ba54` (root detached there; export `2026-12-06a`, confirmed in
flight by the new `one_law__speed_trail_s` key being accepted). Mission over the sea, 500 m, calm, SAU off,
`MAX_TURN_BANK_DEG` 30. Recorder session `b154-card5` (repo root `docs/acceptance/logs-2026-12-06/b154-card5/`,
git-ignored), one mission, t 0 to about 1800 s. Hand-back at the end, automatic (user, 2026-12-06).

## The user's words, verbatim

- *"windows up"*, *"ready"* (x3, one per take state)
- *"take in bank: keep the bank, if it is over 4 deg. If bank <= +-4deg, level off. As it works with the main
  branch."* then *"keep 5 deg"* (the shared `takeover_level_bank_deg` stays 5.0)

## The takes

| Take | State flown by the user | What he did |
|---|---|---|
| 1 | 160 km/h, 484 m, climbing 1.9 m/s, hdg 122 | held 161 km/h, 487-488 m; **the nose went 116.8 -> 113.9 -> 122.4 over about 40 s** against a heading reference of 122.4; steady from about t 160 s |
| 2 | 251 km/h, 499 m, hdg 119 | held 499-500 m, 250 km/h, hdg 118-119 for 60 s; clean |
| 3 | 197 km/h, 513 m, bank -21.2 deg | held the bank (-20.7 deg) and kept turning about 330 deg in 60 s, height and speed exact: the take rule (bank at or over 5 deg is held), confirmed by the user |

Take 1, from the trace: at the take the learnt sideslip at rest was -1.77 deg while the sideslip read 3.6 deg (and
6.9 deg four seconds later); the steered heading held the reference, and the nose followed the sideslip at rest as
it was relearnt (to 5.8 deg by t 160 s). So the nose wandered up to 8.5 deg while the law held its heading.

## Turns at 150 km/h (D7-1)

| Turn | Past (go 2 deg) | +10 s after roll-out (go 1 deg) | Settled error |
|---|---|---|---|
| 100 -> 130 | 1.54 | 0.66 | 0.00 |
| 130 -> 100 | 1.79 | 1.09 | +0.01 |
| 100 -> 190 | 0.48 | 0.92 | 0.00 |
| 190 -> 100 | **4.36** | **3.50** | +0.16 |

The 4 deg short of card 4 is gone (sideslip at rest learnt 6.8 to 6.9 deg, as measured). The 90 deg left turn
went 4.4 deg past. Card 4's turns at 200 km/h went at most 0.2 deg past.

## Speed changes (D7-2, D7-3), replay tool's early nod (go 1 deg)

| Change | Values on | Values off |
|---|---|---|
| 150 -> 250 km/h | early nod 0.82 deg, one reversal, 0.39 km/h past | 2.18 deg, three reversals, 1.50 km/h past |
| 250 -> 150 km/h | 0.56 deg, 0.60 km/h past | 1.73 deg, 1.75 km/h past |
| 150 -> 200 / 200 -> 250 km/h | 0.82 / 0.81 deg | |
| 250 -> 200 km/h (start of card) | 0.78 deg | |

**After slowing 250 -> 150 km/h (U86):** the nose is 4.0 deg off at arrival, 6.2 deg at +5 s, 5.4 at +10 s, 4.0
at +15 s, 2.5 at +20 s, 1.3 at +25 s, 0.7 at +30 s, inside 0.2 deg from +40 s. The same with the two values off.
The user's condition (*"acceptable as long as the heading first stabilizes close to the goal"*) is **not met**: it
first goes 6 deg off.

## Height at 250 km/h

500 -> 600 m: 0.73 m past, collective-limited at 6.4 m/s, height clock down to 0.74, +1.1 s on a plan drawn for the
rate held. 600 -> 500 m: 0.36 m past, 0.26 back, 19.5 s.

## Verdict

- Met: early nod (on 0.56-0.82 deg; off 1.73-2.18 deg: the change is the cause); 150 km/h heading settles on the
  goal; take 2; take 3 by the take rule; heights at 250 km/h.
- **Not met:** the 150 km/h 90 deg left turn (4.4 deg past, 3.5 after 10 s); the nose after slowing to 150 km/h
  (first 6 deg off, U86's condition); take 1's nose wander (up to 8.5 deg, "nothing jumps at take").
- All three misses are the sideslip at rest being learnt late at low speed: it is right only once learnt at rest.

## The user's reading, verbatim (after the card)

*"Yes, I agree to functions. You are welcome to use mathematical functions to calculate values, of anything
really. Function over time or speed or any other value that produces some other value to use for control law.
Highly recommended."*

*"The three misses: none of them are very important as long as the goal is reached, those overshoots are
acceptable. The take at 150 km/h and nose wandering up. If the desired 150 km/h and alt was maintained, then that
is ok. If it caused non-trivial deviations, then it should be fixed."*

From the trace, take 1 held 161 km/h (the speed at the take) and 487-488 m (the stopping height of a take made
climbing 1.9 m/s at 484 m) throughout the nose's wander, bank 0.5 to 3.1 deg. So by the user's test it is
acceptable. The three misses are accepted; the sideslip at rest as a function of speed rides with the next
amendment as a small item, not its own pass.
