# BL-B154 card 8 flight: Stage 4, ground ahead (2026-12-07)

DCS World video game add-on: the simulated Mi-24P. Flown through the debug API by the main loop with the flight
tool's `--floor 0`; the user in the cockpit, steering the route by voice to the main loop. Code:
`feature/bl-b154-one-law` at `ab1b3e95` (root detached; export `2026-12-07b`, confirmed by `ol_gline` in the
trace after the take). Ground slow-down bound 100 km/h (U90/U91 answered again). Mission: Syria map, air start
off Polis, Cyprus (N35 02'38" E32 24'30"), about 400 m, 210 km/h, heading 111. Recorder session `b154-card8`
(repo root `docs/acceptance/logs-2026-12-07/b154-card8/`, git-ignored). Position rebuilt from the trace's
velocities agrees with the world model's ground within 20 m to 50 m.

## The user's words, verbatim

- *"ready"*
- *"turn west"* (during rows 4/5, t about 1137 s)
- *"carry on, current heading"*
- *"do you need terrain or sea?"* (answered: terrain)
- *"coast coming up, turn east for hills"* (t about 1400 s)
- *"carry on"*
- *"crashed. stop and see data"*
- *"windows lost network, data flow stopped early. Rebooting."*
- On the Windows-side trace: *"the log is 1.5GB, that's too large. I'll rather start new flight and you can
  continue the test."* (so the crash's last seconds stay unread; a second flight continues the card)

## What was flown (segments by goal, from the trace)

| t (s) | Row | Goal | Height above ground | Ground | Speed | Notes |
|---|---|---|---|---|---|---|
| 90-126 | setup | 300 m, 200 km/h, heading 000 | 298-404 m | 56-149 m | 194-202 | |
| 126-214 | 1 Floor | "altitude 50" | settled 50.1 m; 49 m lowest | 0-89 m (coast, then the bay) | 198-201 | |
| 214-265 | 2 | "altitude 80" | 50-80 m | sea | 185-203 | |
| 265-420 | 2, 3 | "altitude 50", held 2 min | 50 m steady (status every 20 s: 50 m, v_u 0.0) | sea | 200 | one hold/follow switch |
| 423-1371 | 4, 5 (leg S, then west on the user's word) | "altitude 100", 150 km/h | 52-232 m; 32 s more than 10 % low | 0-624 m | 126-202 | floor's need over 0.5 m/s² for 55 s; 10 hold/follow switches |
| 1371-1551 | 7 | "altitude 50", 150 km/h, heading 090 | 52-164 m, never under 50 m | 68-505 m | 130-152 | need over 0.5 for 85 s |
| 1551-1671 | 8 | "altitude 50", 200 km/h | 48-129 m | 245-627 m | 150-202 | 6 switches |
| 1674-1729 | 10 | "altitude 60", 250 km/h | 60-118 m | 209-411 m | 199-252 | data ends |

**Data ends at t 1728.8 s** with Windows' network lost (the user's word), aircraft at 86 m above ground, climbing
8 m/s, 242 km/h, bank 1 deg, rotor 94 %. The aircraft was lost after the data stopped; what the law did in that
time is not recorded. The main loop's commands after the loss ("altitude 150", "speed 200") had no readback.

## Readings (main loop, from the trace)

- Rows 1 to 3 over the bay: met as far as the status lines read (50 m held, no hunting).
- **The climb is capped at 8 m/s with power spare.** In the last 20 s the height plan's rate stood at its 8 m/s
  top (`ol_ref_h_v` 7.99), lift used 0.99 of 1.24 available, the collective not at its top, the plan's gap
  2-4 m behind; the ground rose under him at up to 12 m/s at 250 km/h (about 17 %). The ground line ahead
  (`ol_gline`) rose 324 -> 486 m in 18 s while he climbed 384 -> 497 m.
- **The ground's speed bound came late and slow.** `ol_v_allow` fell under the flown speed only 4 s before the
  end (237 km/h); the speed plan then comes down at 0.8 m/s² (about 3 km/h per s).
- The floor's need ahead stayed small at the end (0.03-0.3 m/s²): the floor line (45 m) was not threatened at
  86 m; the routine side was what fell behind.
- World model along the last track: ground 445 m rising to about 540 m 1.2 km ahead (about 10 %), then falling.

Analysis per card row (go criteria) not yet done; the crash's last seconds are not in the data.

## Second flight (same day, session `b154-card8b`)

Same start, heading 111 at about 480 m, 195 km/h. The user: *"ready"*. Flown: take; heading 120, 200 km/h;
row 9 at +30 s; row 10 at +170 s; the main loop's guard (35 m above ground: "altitude 150", 200 km/h) fired in
row 10; hand-back after.

| Row | Reading |
|---|---|
| 9 ("altitude 50" from about 470 m, 7-8 m/s descent, toward the slope) | engine RPM lowest 85.7 % (not under 83.5 %, so the spooled-down raise was not reached); rotor 91.4 % lowest; 48.9 m lowest once down, then 52 m to 121 m over the ridges |
| 10 ("altitude 60", 250 km/h) | **13 m lowest**, at t about 327 s on a crest at about 890 m. From t 300 s the ground rose 553 -> 887 m in 29 s (about 11.5 m/s at 210-250 km/h, 20 % and steeper). The height plan's rate stood at its 8 m/s top throughout while the ground line ran 35 -> 290 m above the plan; the aircraft out-climbed the plan (10-12 m/s) on the floor's need, which reached its 5 m/s² cap at t 315 s; collective at its top from t 317 s; lift asked 1.51 of 0.96-1.0 available; rotor 89.5 % lowest. The speed allowed fell 192 -> 12 km/h, but the speed flown came down only 242 -> 191 km/h (the speed plan's 0.8 m/s²). The guard's command came at 33 m, after the collective was already at its top |

**Reading (main loop):** two things together let the ground beat him: the routine climb's 8 m/s top on the height
plan (the plan cannot rise faster than the ground at 250 km/h on 12 % or more), and the ground's speed bound
entering as a goal that the speed plan approaches at the routine 0.8 m/s², so slowing arrives too late to lend
height. The protective side worked as designed but started at 45 m above ground with the ground rising 11 m/s.
Row 11 not flown.

## The user's observations and answer, verbatim (after both flights)

*"approved.*

*My obervations:*
*- with collective changes nose swang left/right sometimes quite a lot. That needs fixing. A few degrees is ok,
here there were large swings.*
*- avoiding terrain that is not within Petroviches capabilities remains Player's responsibility. We do need that
fix you proposed, though."*

"approved" answers the main loop's proposal: amendment 10, (1) the climb asked for grows with what the ground
ahead needs, up to the power available, in place of the fixed 8 m/s top; (2) slowing for ground gets its own,
firmer pace, started early, not the routine 0.8 m/s².

Added while amendment 10 was being designed: *"one idea: with smooth/normal/performance tule, terrain avoidance
would fly performance"* (the parked flight modes; passed to the architect).

On the cockpit readings that stood still (U94), the user: *"map for a moment, mostly in cockpit. I did see
significant nose swings sitting in cockpit at pilots seat, just observing."* Then: *"Update issue: might be a
windows thing. Screen saver. Be looking at another window."*
*"Let's not pay much attention to that now, this is probably a Windows thing that Player needs to handle, not
Petrovich."*
