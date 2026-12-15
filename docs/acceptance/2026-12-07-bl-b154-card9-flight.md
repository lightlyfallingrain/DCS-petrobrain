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

## Card 9b and 9c (2026-12-08): export `2026-12-08a`, row 3 again

Code: `feature/bl-b154-one-law` at `26bf0c7b` (amendment 11, the link-lost hand-back, included).

**Card 9b (session `b154-card9b`): void.** The Windows side ran an older export: `law routine_climb_rate_mps 12`
was refused (*"profile refused: one_law__routine_climb_rate_mps is not a settable one-law setting"*), and a ground
speed bound (`ol_v_allow`, 2 to 34 km/h) appeared through a commanded climb over the sea, the bug fixed in
`2026-12-07e`. The branch had not been pushed. Handed back at 900 m, 100 km/h. The user: *"true. in future, when a
branch is ready for a flight, push it. I keep forgetting that step. I pushed it now."*

**Card 9c (session `b154-card9c`), row 3.** The climb key accepted (`8 -> 12`), so the new export. Over the sea,
heading 000, from 300 m to 900 m with the collective's own lines the only bound, then back to 300 m; the climb
cap 12 m/s for the row, `law reset` after.

| Speed | To 900 m | Speed flown | Climb | `ol_v_allow` | Notes |
|---|---|---|---|---|---|
| 100 km/h | 116 s | 94-138 km/h | 12.0 m/s peak | absent | **three break-offs**, below |
| 140 km/h | 71 s | 137-143 km/h | 12.3 peak, 9.4 mean | absent | collective -0.89 at most, rotor 92.5 % lowest |
| 200 km/h | 74 s | 198-202 km/h | 10.8 peak, 8.9 mean | absent | rotor 88.5 % lowest |
| 250 km/h | 98 s | 247-251 km/h | 7.3 steady | absent | collective at its top, rotor 89.5 % |

**The climb-slows fix holds:** no ground bound in any commanded climb, speed within 3 km/h at 140 to 250 km/h.

**Reading (main loop): at 100 km/h the climb cycles against the rotor line.** Three times (t about 172, 192 and
216 s): collective at its top, climbing 12 m/s, rotor sags to 88 %; the rotor line takes the collective back to
about -0.33; the nose rises to 12-17 deg, the speed to 125-138 km/h, and he sinks up to 5 m/s; then the climb
starts again. About 16 s sinking in all. Not seen at 140 km/h or above. 12 m/s is the row's setting (routine is
8 m/s), but the ground's slow-down bound is 100 km/h with the performance climb, so ground avoidance can reach it.
Not yet analysed or fixed.

For the climb-by-speed function: best near 140 km/h (about 12 m/s), 7.3 m/s at 250 km/h.

Then: turned back south at 250 km/h, too far from land; the user: *"quite a distance from land. I'll restart
mission to get to initial point."* Handed back; rows 4 to 6 on the restarted mission.

**The user on the 100 km/h break-offs (2026-12-08, during card 9d), verbatim,** quoting the main loop's
*"The rotor protection took collective away hard, down to about a third."*:

*"The mistake is `The rotor protection took collective away hard, down to about a third.` -> that is too
aggressive collective lowering. I'd lower it by about 20% then recheck if RPM recovers. If not, another 20% down
and recheck."*

## Card 9d (2026-12-08, session `b154-card9d`): row 4 into the mountains

Restarted mission; take, heading 180, then the user: *"fly east for mountains"*: heading 090, 150 km/h,
"altitude 100" (row 4), t about 110 to 605 s. Then the user: *"turn SW for 5 and 6"*; row 5 begun (heading 225,
250 km/h, "altitude 60") at t 613 s over ground at 1311 m, and the user: *"actually, I'll restart mission"*;
handed back at t about 625 s. Rows 5 and 6 not flown here.

**Row 4 (reading, main loop):** ground 65 m rising to about 1300 m. Height above ground 43 m to 318 m: under 90 m
for 39 s, over 110 m for 382 s of 495 s. Nose within 4.0 deg of the heading throughout (over 4 deg for 0.5 s): the
nose go criterion met. The ground speed bound came and went within seconds; the speed came down twice
(152 -> 124 km/h at t 364-372 s, 149 -> 137 km/h at t 476-492 s) and otherwise stayed at 150 km/h.

- **Lowest 43 m at t 232 s.** He followed a slope down at 7 to 8 m/s (100 m above ground), the valley floor turned
  up (ground 293 -> 343 m in 10 s) while he was still sinking 5 m/s; the floor's need rose to 1.35 m/s² and the
  collective came up from 0.60 to -0.04 over 8 s; then climbing 2.8 m/s at 44 m. A descent following falling
  ground does not see the rise beyond the valley floor early enough at 150 km/h.
- **High most of the time:** the ground line holds clearance above the highest ground ahead, so over broken
  mountain ground he flies 120 m to 240 m above the ground under him. Whether that is the wanted style over
  mountains is for the user.
- The collective at its top once (t 383 s, rotor 89.6 %), climbing 8.7 m/s, no break-off at 140 km/h.

## Card 9e (2026-12-08, session `b154-card9e`): rows 5 and 6, gentle hills south

The user: *"Flight in mountains was acceptable."* and *"ready for 5 and 6, gentle hills south"*. Heading 180;
row 5 (250 km/h, "altitude 60") t about 75 to 196 s, 59 m lowest; row 6 (200 km/h) from t about 200 s.

The main loop read the speed allowed (`ol_v_allow` 72 to 161 km/h for 40 s) against 250 km/h flown as "not
slowing for ground at all". The user, verbatim: *"`Speed bound 99 km/h, but he's still at 247 km/h.` -> there is
enough climb performance at 250 km/h by looking at it > no reason to slow down"*. Reading after that: the
performance blend for speed (`ol_perf_v`) stayed 0, because the climb kept up; slowing only enters when it does
not. `ol_v_allow` alone is not a demand.

**Rows 5 and 6 (reading, main loop):**

| Row | Window | Height above ground | Go | Speed | Ground | Nose | Rotor lowest |
|---|---|---|---|---|---|---|---|
| 5 (250 km/h, "altitude 60") | t 75-198 s | 57-125 m | never under 40 m: **met** | 247-251 km/h | 74-596 m | within 0.5 deg | 89.6 % |
| 6 (200 km/h, "altitude 60") | t 215-320 s | 52-246 m (1 s under 54 m) | never under 45 m: **met** | 197-224 km/h | 223-656 m | within 2.0 deg | 94.5 % |

Climbs up to 8.2 m/s with the collective near its top at 250 km/h; no slowing needed (above). The high end of
row 6 is falling ground at its close. Handed back at t about 320 s, recorder stopped: card 9 done, rows 1 to 6.

**Open from card 9:** the 100 km/h climb cycling against the rotor line (row 3) and the user's step-down idea
for it, to be explored with the user; the 43 m dip after a valley floor (row 4) noted, not raised by the user.

**The user's answers on the rotor-line step-down (2026-12-08), verbatim.** Asked: 20 % of what, and how long
before rechecking:

*"20% or collective travel.*
*check:*
*- 1 s: RPM no longer falling*
*- 2 s: RPM stable or rising*
*- 3 s: RPM rising*
*if any of those checks fail, lower 20% more."*

(Read as "20 % of collective travel".)

**The user, on the two open points of the step-down (2026-12-08), verbatim:**

- How far down, and if the rotor keeps falling: *"if it keeps falling even with lowered collective we have an
  engine out -> out of scope."*
- Giving the collective back: *"this must be gradual. Since the used value caused RPM drop, raise gradually to
  find sustainable collective value."*
- On the "too high" mark: *"clear that value once the current climb ends. RPM drop is speed and engine state
  dependent, so one value would be incorrect later."*
- On when "the climb ends": *""climb ends" could be something like VSI <= +3 m/s (or some ohter value) when not
  in hover."*

**After amendment 12's finding (the right pedal ran out at 100 km/h, not the rotor line), the user, verbatim:**
*"The root cause seems to be max climb at 100 km/h. Solution: speed 130-140 km/h. Then maybe neither protection
law is needed."*

Main loop proposed (1) the ground slow-down stops at 135 km/h, not 100 km/h (superseding U90/U91's 100), and
(2) both protections of amendment 12 parked, not built; and asked: flying under 130 km/h on a commanded speed when
the ground asks for a full climb, (a) speed up to about 135 km/h for the climb and back after, or (b) stay and climb
what 100 km/h allows. The user, verbatim: *"proposal 1 and 2 accepted / option A"*.
