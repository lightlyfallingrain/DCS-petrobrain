### Debug Report: a commanded climb slows him to 100 km/h (BL-B154, card 9, 2026-12-07)

DCS World video game add-on: the simulated Mi-24P.

### Observed Issue

Card 9 row 3, over the sea (ground 0 m): at 250 km/h and 300 m, "altitude 900". From t 1755 s the speed the
ground allows (`ol_v_allow`) stood at 1.1 m/s, the speed plan came down 250 -> 100 km/h in about 35 s, he climbed
at 8 m/s at 100 km/h, and the bound lifted only at t 1821 s, above 810 m. The climbs commanded at 100, 140 and
200 km/h did the same. Expected: over flat ground a commanded climb slows nothing ("a goal is not terrain").

Second: the card's `routine_climb_rate_mps` was refused in flight ("one_law__routine_climb_rate_mps is not a
settable one-law setting").

### Hypothesis

D9-6's set-height line (`step_references` in `flight_law_one.lua`) called
`speed_allowed(track, asl, v, clearance = set height less 10 %)`. The slope it reads is
`(ground ahead + clearance - asl) / distance`. With the goal above him that is positive over flat ground:
the goal's change is read as ground to climb.

### Evidence

- **Verified, trace.** `ol_ground` 0, `ol_gline` 0, `ol_gpts` 15 throughout. `ol_v_allow` 1.105 m/s at t 1755 s:
  8 m/s / ((0 + 810 - 300) m / 70 m), 70 m being the nearest distance the function allows (speed x 1 s). It is
  absent before the command (goal 300 m, he is at 300 m) and again from 810 m (t 1821 s), which is the set height
  less 10 %: exactly where the formula's numerator changes sign.
- **Verified, toy, before the fix** (flat ground at 0 m, the grid relayed): "altitude 900" from 300 m at 250 km/h:
  speed goal flown 100 km/h, speed 99.5 km/h. "altitude 80" from 50 m at 200 km/h (card 8 row 2, flown 185 km/h
  lowest): speed 175 km/h. So card 8 row 2 is the small case.
- **Why the bench missed it:** test (bh) ("a goal is not terrain") runs the toy without `ground`, which hands the
  law the ground under him but no grid points, so `speed_allowed` had nothing to read. In flight the sea relays
  15 points.

### Fix Applied

`flight_law_one.lua`, `step_references`: the set-height line's clearance is
`min(set height less 10 %, his height over the ground under him)`. Under the set height the slope is then
`(ground ahead - ground under him) / distance`: the ground's own rise, nothing of the goal. At or above the set
height nothing changes. The floor's line (floor in force less 10 %, all points) is untouched; it is a protective
line, not a goal. `tools/replay_one_law.py --ground` carries the same line.

Not switchable: it corrects a defect inside `ground_ahead` 1; `ground_ahead` 0 is still the law as built,
bit for bit.

In-flight key: `routine_climb_rate_mps` is the profile's top-level value, not in the `one_law` block, and
`flight_test.py law KEY` always sends `one_law__KEY`. `debug_api.lua` now takes
`one_law__routine_climb_rate_mps` (`ONE_LAW_SHARED_KEYS`), 4 to 15 m/s (first cut: half the shipped 8; above the
8.5 to 10.5 m/s flown, under the 25 m/s sane ceiling). The card sends
`flight_test.py law routine_climb_rate_mps 12`. **It is one number with several readers:** the height plan's
climb, the ground line (share x it) and the floor's line, D9-6's speed the ground allows, and D10-1's routine
end all move with it (today's law reads it too; restored at reset and mission stop). Over the sea only the
height plan's climb matters.

Export `2026-12-07e`.

### Verification

- New tests (bp): over the sea, "altitude 900" from 300 m at 250, 200 and 140 km/h, "altitude 80" from 50 m at
  200 km/h and a descent 900 -> 300 m: speed goal flown equals the commanded speed on every step, D9-6 gives no
  bound, the height is reached. And a commanded climb into (bb)'s 15 % flank at 250 km/h still slows (goal flown
  120 km/h) and never goes under his starting height.
- (bb), (bg), (bi), (bj), (bk) and every other ground test: unchanged, pass as they were (in them he flies at or
  near the set height, where the line is the same).
- Two recorded digests moved and were re-recorded: (bd)'s scenario commands "altitude 150" from 100 m, which the
  law of 1.19 and of amendment 10 slowed for. With that command taken out of the scenario, the law before and
  after the fix write the same digest for all three profiles checked, so nothing else moved. The `ground_ahead` 0
  digest did not move.
- aircraft-layer: `ruff format --check`, `ruff check`, `mypy src`, `mypy --strict tools/replay_one_law.py`,
  `luac5.1 -p` on the three touched Lua files, whole suite 2462 passed, 17 xfailed.

Not flown. To fly: card 9 row 3 again; `ol_v_allow` must stay absent through a climb over the sea.
