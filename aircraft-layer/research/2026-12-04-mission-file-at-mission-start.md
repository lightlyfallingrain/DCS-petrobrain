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
