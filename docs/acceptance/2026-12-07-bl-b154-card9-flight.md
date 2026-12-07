# BL-B154 card 9 flight: amendment 10 and 10a (2026-12-07)

DCS World video game add-on: the simulated Mi-24P. Flown through the debug API by the main loop (`--floor 0`);
the user in the cockpit. Code: `feature/bl-b154-one-law` at `92346abd` (root detached; export `2026-12-07d`,
confirmed by `ol_climb_top` and `ol_ball_deg` in the trace). Same mission and start as card 8 (off Polis).
Recorder session `b154-card9` (repo root `docs/acceptance/logs-2026-12-07/b154-card9/`, git-ignored). Row 0
(frozen readings) not flown, by the user's earlier word.

## The user's words, verbatim

- *"ready"*
- *"note: a jerk at about 01:30 came from me swithing seats, ignore that"* (t about 90 s; before row 1)
- *"note that you are in terrain now, that affects data"*
- *"still over terrain. keep heading, speed up to 250"*
- *"set alt 300 m, I'll tell you when back over sea"*
- *"over sea, continue flight"*
- *"you already have data for row 3 at 100, 140, 200 km/h, only 250 got over terrain. repeat 250 km/h only"*
- On the main loop's finding (below) and choice (a) fly on / (b) stop and fix first: *"b"*

## Readings (main loop, from the trace)

| Row | Reading | Go |
|---|---|---|
| 1 nose at 150 km/h, as built (`slip_pedals` 0), "altitude 200/300/200" over the bay | nose at most 6.1 deg off 000, 9.9 deg movement in 10 s, ball 0.110 | not judged (shows the fault) |
| 2 the same, amended (`slip_pedals` 1), "300/200/300" | **nose at most 1.2 deg off, 1.9 deg in 10 s**, ball 0.064, pedals -0.01..0.53 | met (3 deg / 4 deg) |
| 2b turns 150 (90 left, 90 right), 200 and 250 (30, 90, 60) | the turns run to their end: 0.3-0.7 deg past; two were cut short by the main loop's next command (timing, not the law) | met where flown to the end |
| 3 climb by speed | **void.** The in-flight `routine_climb_rate_mps` was refused ("not a settable one-law setting"), so the cap stayed 8 m/s; and every climb slowed to 100 km/h (below) | |

**Finding: a commanded climb slows him to 100 km/h, over the sea.** At 250 km/h, 300 m, "altitude 900": from
t 1758 s `ol_v_allow` fell to 1.07 m/s (the speed the ground allows), the speed plan came down 250 -> 100 km/h
in about 30 s, he climbed 8 m/s at 100 km/h, and sped up again only near 900 m (t 1826 s). Ground 0 m
throughout. The 100, 140 and 200 km/h climbs did the same. Reading (inferred): D9-6's set-height line takes the
*set height* as clearance over the ground ahead, so a new, higher goal reads as steep ground: a goal is read as
terrain. Present since amendment 9; card 8 row 2 ("altitude 80" from 50 at 200 km/h: 185 km/h lowest) is the
small case of it.

Rows 4 to 7 not flown: the user chose to fix the finding first. The hand-back after the stop had no reply; the
trace had stopped at t 2300 s (the mission ended).
