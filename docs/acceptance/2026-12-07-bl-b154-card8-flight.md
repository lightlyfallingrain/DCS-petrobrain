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
