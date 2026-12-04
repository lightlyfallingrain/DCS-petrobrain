# Which mission file is "the mission" at mission start — evidence from existing DCS logs

**Date:** 2026-12-04
**Written by:** architect (BL-15 Stage 2 planning, `plans/bl15-mission-start/plan-stage2.md`), from
logs already on disk. No DCS box was reachable; nothing here was probed live.
**DCS version:** the logs below are from 2026-09-26 and 2026-10-06 sessions (build not re-read).

Context: Petrobrain is a hobby add-on for the DCS World video game; this note is about the
simulator's mission-file handling, nothing real.

### Question

BL-15 Stage 2 sends the running mission's `.miz` from the Windows box to the Mac. Which file is
that, what path does a Hook script get for it, and is the path or its modification time a usable
"has this mission changed since it was read" key? `DCS.getMissionFilename()` has never been called
by this project (`2026-10-19-theatre-detection-at-mission-start.md`, finding 2).

### Findings

1. **DCS flies every mission from a temporary copy, `%TEMP%\DCS\tempMission.miz`.**
   **Evidence: observed in logs (6 of 6 mission loads).** Source: `win-mac-sync/from-windows/
   dcs.log`, `dcs2.log`, `dcs.crew-behaviour-sortie.log`, `dcs-logs/dcs.log`:

   ```
   2026-10-06 13:21:30.176 INFO Dispatcher (Main): loadMission C:\Users\<user>\AppData\Local\Temp\DCS\tempMission.miz
   2026-10-06 13:21:30.176 INFO WORLDGENERAL (Main): loading mission from: "C:\Users\<user>\AppData\Local\Temp\DCS\tempMission.miz"
   ```

   So the path and modification time of *the file DCS loads* change on every start. A cache keyed
   on that path's timestamp would re-read the mission at every restart (breaks "a restart of the
   unchanged mission never re-runs").

2. **A third-party Hook (OpenKneeboard) logs the original mission path at `onMissionLoadBegin`,
   most of the time.** **Evidence: observed in logs; the API behind it is inferred.**

   ```
   2026-10-06 13:21:30.294 INFO OpenKneeboard (Main): onMissionLoadBegin: tempMission
   2026-10-06 13:21:30.294 INFO OpenKneeboard (Main): Mission: C:\Users\<user>\Saved Games\DCS\Missions\current-probe.miz
   2026-10-06 13:49:28.853 INFO OpenKneeboard (Main): Mission: C:/Users/<user>/Saved Games/DCS/Missions/Outpost//M03.miz
   2026-09-26 11:44:39.487 INFO OpenKneeboard (Main): Mission: C:\Users\<user>\AppData\Local\Temp\DCS\tempMission.miz
   2026-09-26 11:52:54.858 INFO OpenKneeboard (Main): Mission: C:\Users\<user>\Saved Games\DCS\Missions\current-probe.miz
   ```

   Four of five name the original file under `Saved Games\DCS\Missions\` (one with forward slashes
   and a doubled `//`, the shape of a path built by concatenation, as a menu browser would); **one
   names the temp copy itself**. OpenKneeboard reads mission kneeboard pages out of the `.miz`, the
   same need this project has; that it uses `DCS.getMissionFilename()` for this line is this note's
   inference, not checked against its source. The `onMissionLoadBegin: tempMission` line suggests
   `DCS.getMissionName()` returns the temp copy's stem, not the mission's name.

   What made 2026-09-26 11:44 different (Mission Editor "Fly", an instant action, a first load of
   the session) is not knowable from the log. The user starts missions from the mission menu
   (BL-15 goal check, Q11), which the `Outpost//M03.miz` line plausibly is.

3. **`onSimulationStart` fires once per load, about 10–60 s after `loadMission`** (the briefing
   screen in between), and before `loadMission Done: Control passed to the player`. **Evidence:
   observed.** A Hook therefore has the path well before the player is in the cockpit, and
   `onMissionLoadBegin` would give a head start of the briefing-screen time.

### Consequences for the design

- The file DCS loads is the temp copy; the file the user edits is the original. Neither path nor
  modification time is reliable on its own as a reuse key: the temp copy's changes every start, and
  the original's path is not always what the API returns (finding 2, one case in five).
- A key computed from the mission's **content** survives both: if the original and the temp copy
  carry the same `mission` table, they hash the same, and an edit changes it. Whether DCS copies the
  `mission` entry byte-for-byte into the temp file is **unverified** — the probe below settles it.

### What a probe must confirm (BL-15 Stage 2, Stage 0)

A throwaway Hook, deployed by hand and deleted afterwards, logging at `onMissionLoadBegin` and
`onSimulationStart`:

- `DCS.getMissionFilename()`, `DCS.getMissionName()`, `lfs.tempdir()`, and `lfs.attributes(<path>)`
  (`mode`, `size`, `modification`) for both the returned path and the temp copy;
- for a mission-menu start, an in-sim restart, a campaign mission, and (optional) Mission Editor
  "Fly".

Then the user copies the original `.miz` and `tempMission.miz` from that session into
`win-mac-sync/from-windows/`, and on the Mac: compare the SHA-256 of each file's `mission` and
`l10n/DEFAULT/dictionary` entries, and whether `KNEEBOARD/IMAGES/` and `l10n/DEFAULT/*.png` survive
in the temp copy.

### Unresolved

- Whether `DCS.getMissionFilename()` exists in this build's Hook state and what it returns (doc
  says "file name of the current mission", nil for an MP client).
- Whether the temp copy's `mission` entry is byte-identical to the original's.
- Whether the temp copy persists after load (it is read by the collector seconds later).

**All three answered by the probe below (2026-12-04, evening).**

## Probe results (2026-12-04)

Flown by the user with `dcs-export/petrobrain-mission-file-probe-hook.lua`, 23:29 to 23:45 local, one DCS session.
Data (git-ignored): the repo root's `docs/acceptance/logs-2026-12-04/bl15-stage2-probe/` (the Hook's log and the
comparison scripts `probe_cmp.py`, `probe_sem.py`, `probe_player.py`); the ten copied `.miz` files are in
`win-mac-sync/from-windows/petrobrain-mission-file-probe/`. Reading by the main loop.

| # | Card block | `getMissionFilename()` (both callbacks) | Player's first route point, original → temp copy |
|---|---|---|---|
| 1 | A, mission menu, cold | `.\Mods\aircraft\Mi-8MTV2\Missions\Single\1. Documents.miz` | `TakeOffParking` → same |
| 2 | B, restart of 1 | same as 1 | same as 1 |
| 3 | C, hot start | `.\Mods\aircraft\Mi-8MTV2\Missions\quickStart/Syria - Mi-8 - Hot Start.miz` | **`Turning Point` at 150 m, 11.8 km from the unit → `TakeOff` ("From Runway"), alt 0, at the unit** |
| 4 | E, campaign | `./Mods/campaigns/Mi-24P Outpost/M01.miz` | `TakeOffGround` → same |
| 5 | D, air start | `.\Mods\aircraft\Mi-24P\Missions\quickStart/Mi-24P_CAUC_IA_Free Flight.miz` | `Turning Point`, 75 m → same |

(The Hook's start counter and the copied files' numbers differ for 4 and 5; the pairs match by size.
Mission Editor "Fly" was not flown.)

1. **`DCS.getMissionFilename()` named the original file in 5 of 5 starts**, at `onMissionLoadBegin` and
   `onSimulationStart` alike, including a restart, two quick starts and a campaign mission. The path is
   **relative to DCS's working directory** (`.\Mods\...`, slashes mixed), so the Hook must make it absolute
   (`lfs.currentdir()`) before the collector can open it. `DCS.getMissionName()` returns `tempMission` every time.
2. **The temp copy is `lfs.tempdir() .. "tempMission.miz"`** (`C:\Users\<user>\AppData\Local\Temp\DCS\`); it
   exists at both callbacks. A restart rewrites it (new modification time) with identical bytes.
3. **The temp copy is not the original, in bytes or in content.** DCS re-serialises every Lua table (other key
   order, tabs) and normalises the mission: empty countries dropped and the rest renumbered, default fields added
   (`coldAtStart = false` on units), empty `trig`/`result` tables added, `currentKey` bumped. `options` becomes the
   player's own settings (VR etc.). `warehouses` and `mapResource` are equal as data; `dictionary` equal as data in
   3 of 4 missions.
4. **The temp copy is what DCS actually flies, and it can disagree with the original on the start.** In the quick
   start "Syria - Mi-8 - Hot Start" the original's first route point says air start; the temp copy says take-off at
   the unit. Read from the original, the plan's U2 rule would call a hot start an air start.
5. **Images survive**: entry counts equal in every pair (12, 1, 3, 28 images; kneeboard 4, 0, 0, 10).
6. **The reuse key over the temp copy is stable across a restart** (starts 1 and 2 give one key). Whether DCS
   writes the same bytes again after DCS itself restarts is not shown (one session only).

**The user on finding 4, verbatim:** *"Syria - Mi-8 - Hot Start -> this was surprisingly from an aircraft
carrier. and therefore above ground level. An unusual case that we need not consider."* So the one disagreement
is a ship start, out of scope; in the four ground and air starts the original and the temp copy agree on the start.

**What it meant before that answer (superseded by the next paragraph):** read the mission's content (route,
start kind, briefing) from the temp copy, because that is what DCS spawns from; the original's path is reliable
for a key. U1's premise ("the temp copy's mission table matches the original") does not hold.

**Decided (user, verbatim, quoting the first recommendation):** *"Read the content from the temp copy <- this"*.
So: **the content (route, start kind, briefing) is read from the temp copy; the reuse key is the hash over the
original's tables** (the first recommendation's pair; the main loop's reading of the answer, said back to the user),
with the temp copy's own tables as the key when the original's path is missing or unreadable.

**The alternative offered after the carrier answer, not chosen:** with ship starts out of scope, the
original file is enough on its own: `getMissionFilename()` names it every time, it does not change between starts,
and its start agrees with what DCS flies. Read and key the original; fall back to the temp copy only when the
original's path is missing or unreadable. U1's key is unchanged in kind (a hash over the original's tables).
