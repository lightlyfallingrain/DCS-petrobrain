# Pilot-brief fields (images, Follow/attack tasks) — real-bytes check against the CSAR mission

Context: Petrobrain is a hobby add-on for the DCS World flight-simulation video game. Everything
here concerns the simulated mission file format; nothing here controls real hardware.

Checked directly against `win-mac-sync/from-windows/mission-files/mi-24-syria-csar/` (read via the
vendored Lua parser, not committed — third-party content; unpacked on disk, zipped locally into a
`.miz` for this check) while planning/implementing `plans/mi-brief-prose/plan.md` (MI-8, Stages 0–3).
Equivalent to an investigator pass; done directly because parsing the real file is more certain than
a web/forum search, the same posture `miz/reader.py`'s own docstring and the predecessor plan
(`2026-12-07-briefing-fields-real-bytes.md`) established.

## Briefing images (`pictureFileName<R|B|N>` → `l10n/DEFAULT/mapResource`)

- `mission.pictureFileNameR`/`pictureFileNameB`/`pictureFileNameN`/`pictureFileNameServer` are each
  present as top-level `mission` keys — arrays of `ResKey_ImageBriefing_<n>` strings (DCS's
  Lua-table-as-array shape, integer keys `[1]`, `[2]`, ...). Confirmed on this mission:
  - `pictureFileNameR` = `{ "ResKey_ImageBriefing_420", "...421", "...422", "...423", "...424" }`
    (5 entries, red side).
  - `pictureFileNameB` = `{}` (empty array, present as a key — not absent).
  - `pictureFileNameN` = `{}`.
  - `pictureFileNameServer` = `{}` (never read by this parser — no side, server-only content, per
    the plan).
- `l10n/DEFAULT/mapResource` is a separate zip member, a flat Lua table
  `mapResource = { ["ResKey_ImageBriefing_420"] = "6-1ENG.png", ... }` — parsed with the same
  vendored Lua parser `miz/reader.py` already uses for `l10n/DEFAULT/dictionary`. Resolved on this
  mission:
  - `420` → `"6-1ENG.png"`, `421` → `"M6-1ENG.png"`, `422` → `"M6-2ENG.png"`, `423` →
    `"M6-3ENG.png"`, `424` → `"M6-4ENG.png"`.
- The resolved files live at `l10n/DEFAULT/<filename>` in the zip (confirmed `l10n/DEFAULT/
  6-1ENG.png` exists) — **not** at the zip root, **not** under `l10n/RU/` (that folder carries the
  Russian-language duplicates of the same filenames, per the explore notes' "Images: l10n/DEFAULT
  only" decision — never read by this parser).
- `l10n/DEFAULT/mapResource` is genuinely optional (the synthetic fixture and, per the plan's prior
  pass, at least one other sample mission carry no such member) — `miz/reader.py` tolerates its
  absence the same way it already tolerates an absent `theatre` zip-root file: an empty resolution
  table, not a parse failure.

## `Follow` task (the Mi-8 pair, groups 732/733)

- `0MI-8MTV2-21` (group id **732**) flies a 22-waypoint loop north through the player's own WP1 area
  and back to land at Khmeimim — no `Follow`/`Escort` task itself.
- `0MI-8MTV2-252` (group id **733**) has, at its waypoint 1 (`x=44691, y=6721, alt=200`):
  ```
  task.params.tasks[1] = {
      id = "Follow",
      params = { groupId = 732, lastWptIndex = 16, lastWptIndexFlag = true, pos = {x=-150, y=10, z=10} },
  }
  ```
  — confirms the plan's stated shape: `route.points[*].task.params.tasks[*]` with `id: "Follow"` and
  `params.groupId: <int>` naming the **followed** group's own `Group.group_id` (732, `0MI-8MTV2-21`'s
  id — not 733's own id, and not a name string). `252`'s own final waypoint then carries a `Land`
  task with `duration: 3900` (the ~65-minute pickup hold), at a target position
  (`x=85217.41, y=16288.59`) distinct from the waypoint's own coordinates (`x=89037, y=17331`) — the
  `Land` task's `x`/`y` is the actual touchdown point, not the route point it's attached to.

## `AttackGroup` task (the Su-25 pair, group 730, target group 725)

- `SU-25-30` (group id 730) carries, at its last waypoint (`x=82214, y=2791, alt=4500`):
  ```
  task.params.tasks[1] = {
      id = "AttackGroup",
      params = { groupId = 725, attackQtyLimit = false, expend = "Auto", weaponType = 9663676414, ... },
  }
  ```
  — confirms `AttackGroup`'s shape: `params.groupId: <int>` naming the **target** group (725,
  `FSA`, blue side, `category = "vehicle"`, not hidden). `Group.category` is already parsed
  (`miz.tree.Group.category`) and gives a clean fixed/mobile test: `category == "static"` is fixed,
  anything else (here `"vehicle"`) is not — confirms the plan's Stage 4 test and its own named gap
  (an emplaced-but-non-static SAM radar would also read `"vehicle"`, not caught by this test).

## `Orbit` task (Su-33 CAP group 729, WingLoong UAV group 716)

- Both carry `task.params.tasks[*] = { id = "Orbit", params = { pattern = "Race-Track", altitude,
  speed, ... } }` on one waypoint each, confirming the plan's stated shape — no `groupId`, since an
  orbit names no other group.

## Measured geometry, and a found discrepancy with the plan's own worked table

Own ship (group id 731, callsign 53) route: WP0 `(42926, 6270)` (Khmeimim), WP1 `(70033, 13344)`,
alt 618 m — straight-line distance 28 016 m, matching the mock's "15°, 28.0 km → WP1" exactly, and
confirming the coordinate units are metres.

Measured point-to-route distances (own WP0→WP1 leg) for every other-side flight's relevant
waypoint, computed directly against the real file (not estimated):

| group | waypoint checked | distance to own route | alt | plan's stated expectation |
|---|---|---|---|---|
| `0MI-8MTV2-21` (732) | wp20 `(70217,13440)` | 208 m | 400 m | relevant (True) |
| `0MI-8MTV2-252` (733) | wp1 `(44691,6721)` | 9 m | 200 m | relevant (True) |
| `UAV-1` (716) | orbit wp `(72809,12702)` | 2 849 m | 6 000 m | relevant (True, altitude ignored) |
| `Rotary-3` (530, Mi-26, parked) | only wp `(42752,5383)` | 904 m | 29 m | **not relevant (False)** |
| `SU-35-23` (729, Su-33 CAP) | orbit wp `(53631,5629)` | 3 323 m | 4 500 m | **not relevant (False)** |
| `SU-25-30` (730, AttackGroup) | task wp `(82214,2791)` | 16 117 m | 4 500 m | relevant (True, per the plan's own amendment) |

The Mi-8 pair and the WingLoong UAV reproduce exactly as the plan's worked table expects under the
four tests as written (Implementation Plan item 3). **The other three do not, taken literally:**

- **`Rotary-3` (parked Mi-26)** is 904 m from ownship's own departure leg (because it is parked at
  the same airfield) and at 29 m altitude — this satisfies the "low and in area" test exactly as
  worded, producing `relevant = True`, not the `False` the plan's table states. Implemented with one
  documented guard not written in the plan's own stage text (`filter/relevance.py`'s module
  docstring, "Deviation"): a flight whose own route never leaves the ground (fewer than two
  waypoints) is excluded from every geometry test, since a single parked position cannot show where
  a flight *operates* — and, left unguarded, it reinstates "same departure base" as a relevance
  signal through the back door, which the explore notes explicitly reject ("same base may launch
  very different flights - no"). With the guard, `Rotary-3` correctly reads `False`.
- **`SU-35-23` (Su-33 CAP)** orbits only 3 323 m from ownship's own departure leg — well inside
  `PLAYER_BUBBLE_RADIUS_M` (10 000 m) — while flying a real `Orbit` task, so the "operating in the
  area" test (altitude ignored by design, per the Q4 answer) reads `True` under the four tests
  exactly as written. The plan's table says `False`. No guard in this implementation changes this;
  flagged for Reviewer/user rather than resolved by inventing a fifth, unstated test.
- **`SU-25-30` (AttackGroup)** is 16 117 m from ownship's own route at the waypoint carrying the
  task — outside the bubble, so "operating in the area" reads `False` under the four tests as
  written, not the `True` the plan's amendment describes. The amendment's own text ("Su-25s ~4 km
  from the pickup") measures distance from the **target group's** actual position (FSA, ~90 km,
  18 km — never read by this filter, no-omniscience) to the pickup, not from the Su-25's own task
  waypoint to ownship's route — those are two different distances, and the filter only ever has the
  second one available without reading enemy position.

No code in this plan reads an enemy group's position for the relevance filter, so there is no
mechanism available (consistent with the plan's own invariants) to recover the `~4 km` reading
without breaking no-omniscience. This is reported as a finding for Stage 3's own tests to document
honestly (asserting the measured outcome, not the plan's prose table) rather than silently patched.

## Not cross-checked this pass

`win-mac-sync/from-windows/t/mi-24-syria-flaming-aleppo/M04.miz` and `win-mac-sync/from-windows/t/
Mi-8-syria-resque-angels/Mi-8MTV2 - Syria - Rescue Angels.miz` (the predecessor plan's own two
sample missions, used to cross-check whether either has a non-empty blue-side `pictureFileNameB`)
are **not present in this checkout** (`win-mac-sync/from-windows/t/` does not exist here) — stated
plainly rather than guessed at. The CSAR mission's own `pictureFileNameB`/`N` are both confirmed
empty arrays (not absent keys), which is enough to exercise `miz/reader.py`'s "empty array yields
`()`" path even without the cross-check.
