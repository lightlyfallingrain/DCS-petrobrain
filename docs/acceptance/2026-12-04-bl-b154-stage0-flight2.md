# BL-B154 Stage 0, flight 2, flown through the debug API (2026-12-04)

DCS World video game add-on; the simulated Mi-24P. Branch `feature/bl-b154-one-law` at `7bdd789f`, today's law
flying (`law=rules`). Flown by the main loop with `body-layer/tools/flight_test.py` (the `debug-flight` skill);
the user started the mission and watched. The items are `stage0-analysis.md` section 6. Recording (not
committed): the repo root's `docs/acceptance/logs-2026-12-04/bl-b154-stage0-flight2/` (`trace.jsonl` 61 MB,
`events.jsonl` with every run's window and metrics, `acks.jsonl`, `said.jsonl`, `state.jsonl`). Mission time in s.

## The user's words, verbatim

- On U72 to U74: *"as recommended."*
- *"Do you need the second flight now or implementation first?"*, then *"flight available, proceed"* and, after
  the branch was deployed, *"on branch, flight available"*.

## What was flown

| # | Item | Mission time | Where | Notes |
|---|---|---|---|---|
| 1 | Written steps ±0.05, all four controls, in a steady left turn at 150 km/h | 167.0-209.2 | ~500 m AGL | Bank 42-45°, 1.40-1.47 g, collective lift ~0.75 during the steps. Roll-in slowed for this item with `heading_accel_cap_deg_s2` 6 → 2 and `t_roll` 2 → 6 (debug `set`, reset after). A first "turn left" with the normal settings (87-92 s) overshot to 57° bank within 2 s and was stopped |
| 2 | Raise of 0.3 at 275 km/h, 0.10 forward stick with it, stick otherwise held | 319.0-325.1 | ~700 m | Faster than specified: raise over 0.25 s, held 2.5 s |
| 2b | Same, as specified | 698.7-705.7 | ~710 m | Raise and forward stick over 0.75 s, held 3 s |
| 3 | Raise of 0.3 while sinking 5 m/s at 250 km/h, stick held | 388.3-394.6 | ~650 m | Sink set with `routine_descent_rate_mps` 8 → 5 (reset after); lift −0.15 → +0.15 |
| 4a | Lift −0.65 until engines < 82 %, then up to +0.35 at 0.4 /s | 459.1-478.5 | 700 → ~600 m | |
| 4b | Same, at 0.2 /s | 532.1-554.0 | 700 → ~600 m | |
| 4c | Lift −0.65 for only 2 s (engines 88 %), then up to +0.35 at 0.4 /s | 607.5-619.9 | ~690 m | |
| 5 | Wind leg | not flown | | needs a mission with wind |

Items 2 to 4 at about 700 m, not 500 m: the first flight's raise at 275 km/h lost 210 m and the guard's floor is
300 m (*"consider 730 AGL ok"*). No guard tripped; no run was void.

## Observations (main loop's first reading of the trace; for the analysis to check)

1. **Item 1:** the turn held 42-45° bank through all eight steps at 1.4-1.47 g; the 1.4 g half of the go can be
   computed from it.
2. **Items 2 and 2b: forward stick going in with the raise holds the nose at 275 km/h.** Item 2: pitch within
   0.8° over 2.75 s, pitch rate at most +0.6 °/s. Item 2b: pitch −7.3 → −10.6°, pitch rate −4.3 to +0.8 °/s,
   so 0.10 at that pace is if anything slightly much. The first flight's same raise with the stick held reached
   +47 °/s.
3. **Item 3: a raise while sinking 5 m/s at 250 km/h, stick held, put the nose down** at a steady −1.3 to
   −1.5 °/s for 3 s (pitch −2.7 → −7.2°); from level at 250 km/h the same raise put it up at 4.5 °/s.
4. **Item 4: the engine factor shows.** Rotor RPM during the raise and its 2 s hold:

   | Run | Engines at the raise | Rotor at the raise | Lowest rotor | Drop |
   |---|---|---|---|---|
   | 4a, 0.4 /s | 79.0 % | 97.6 % | 93.3 % (still falling at the end of the hold) | 4.3 % |
   | 4b, 0.2 /s | 79.3 % | 97.6 % | 95.2 % | 2.4 % |
   | 4c, 0.4 /s | 88.5 % | 96.6 % | 95.0 % | 1.6 % |

5. **The ramped hand-back** (1 s, new in the tool) gave pitch excursions of about 3 to 9° and pitch rates up to
   ~9 °/s after the spool-downs, where the law had wound up during the low collective; the 4a-4c hand-backs
   include the law taking the collective to its top (rotor 89-91 % at +10 s), not part of the measured raise.
