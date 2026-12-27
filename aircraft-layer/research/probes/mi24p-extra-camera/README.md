# Mi-24P extra camera test

DCS World video game add-on: simulated aircraft only. Probe, not pipeline code.
Background: `../../2026-12-27-shkval-tv-camera-and-image-export.md` (probe 2).

**Questions:** does the shared `ccGunCamera` load in the Mi-24P, does it render without the guns firing, and does DCS
re-read its angle in flight (can Lua aim it)?

**Changes to DCS** (owner-approved exception to the read-only rule, 2026-12-27): two entries in the Mi-24P
`device_init.lua` and a `PetrobrainCameraTest` folder beside it, plus a hook and a backup in Saved Games. `restore`
undoes all of it. Single-player only while installed: multiplayer integrity checks may fail.

## Result so far (2026-12-27, DCS 2.9.32.30490, Mi-8 option ON)

- **DCS loads the added entries.** The diagnostic panel appeared, although `dcs.log` reports `IC fail` for the changed
  `device_init.lua`. It is drawn in the 3D cockpit in front of the sight, not on the screen, so an added
  indicator can display inside the Mi-24P cockpit.
- **No camera picture.** Boxes 2, 3 (the camera's) and 4 stayed black in the MOTION, FIRE and AFTER screenshots. Box 1
  stayed flat gray; its source is unknown. No script error.
- **Control:** the owner saw no picture in the Mi-8 either, with the option ON. The class does not visibly work even in
  its own module, so this route is dropped. Follow-up: `../extra-view-monitor-profile/`.

## Control: the game's own camera (no changed files needed)

Fly the Mi-8 with gun pods or the nose gun, option ON. Switch on the Gun Camera (RAlt+C) and look bottom right before,
during and after firing. This shows what `ccGunCamera` needs before it films.

## Run 1: is it loaded, does it work?

1. In DCS: Options > Special > Mi-8MTV2 > Gun Camera = **ON**. Quit DCS.
2. From the repository root:
   `python3 aircraft-layer/research/probes/mi24p-extra-camera/camera_test.py install`
   (run it with `restore` first if an older version is installed).
3. Start DCS and fly the Mi-24P from the pilot seat, single-player, in daylight, with gun ammunition. Follow the
   on-screen stages (about 2 minutes).
4. In front of the sight is a black panel with four numbered boxes, one per render target. The camera uses target 3.

| Panel | Meaning |
|---|---|
| No panel | DCS does not load the added entries |
| Panel, outside view in box 3 | The camera renders; only its own display is hidden |
| Panel, no outside view in any box | Loaded, but the camera is not started (or its target or position is wrong) |

## Run 2: can it be aimed? (only if run 1 shows a picture)

1. Quit DCS, then run `camera_test.py restore` and `camera_test.py install --aim-test`.
2. Fly level. A picture that nods up and down by itself means DCS re-reads the angle, so Lua can aim it. A steady
   picture means it is read once, so this class cannot be aimed this way.

## Afterwards

Quit DCS, run `camera_test.py restore`, and set the Mi-8 option back to what it was.

Evidence, both in Saved Games: `Logs/dcs.log` (`PetrobrainCameraTest`, `ccGunCamera`, Lua errors) and `ScreenShots/`.
