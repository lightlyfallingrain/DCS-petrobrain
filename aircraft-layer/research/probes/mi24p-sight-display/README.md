# Mi-24P 9K113 display test

DCS World video game add-on: simulated aircraft only. Probe, not pipeline code.
Background: `../../2026-12-27-shkval-tv-camera-and-image-export.md` (independent view section).

**Question:** the 9K113 device appears to share the Shkval's sensor class. Does a plain `ccIndicator` linked to it, with
its own render id, make DCS draw the sight camera's picture? A negative result is expected: it needs the scene render to
be in the shared base class, and no evidence for that was found.

## Result (2026-12-27, DCS 2.9.32.30490): negative, route closed

- Both displays appeared, so the linked entry loaded. No Lua error in `dcs.log`.
- **No outside view in any box** (pilot's report; also the LOOK and SEARCH screenshots). Box 1 is flat gray, as in the
  first camera test.
- The sight was in use: Petrovich answered SEARCHING, and the TURN screenshot shows ED's own sight view working.
- The flight ended in the OPERATOR stage, so the BACK stage was not reached and has no screenshot.

**Changes to DCS** (owner-approved exception to the read-only rule, 2026-12-27, for this test): two entries in the Mi-24P
`device_init.lua` and a `PetrobrainSightTest` folder beside it, plus a hook and a backup in Saved Games. `restore`
undoes all of it. Single-player only while installed: multiplayer integrity checks may fail.

| Display, in front of the sight | Purpose |
|---|---|
| Upper panel, boxes TARGET 1 to 4 | Control: shows that the test loaded, and the content of each render target |
| Lower display, LINKED TO 9K113 | Under test: linked to `devices.I9K113` with render id 2 |

## Run

1. Quit DCS. If the monitor profile test is still installed, restore it first
   (`../extra-view-monitor-profile/view_test.py restore`).
2. `python3 sight_display_test.py install`
3. Fly the Mi-24P from the pilot seat, single-player, in daylight. Follow the on-screen stages (about 3 minutes).
4. Quit DCS, `python3 sight_display_test.py restore`.

| Result | Meaning |
|---|---|
| Neither display | DCS did not load the entries |
| Upper only | The linked entry failed; see `dcs.log` |
| Both, no outside view while the sight was on | The shared classes do not draw the camera: route closed |
| Outside view only after using the operator seat | The picture needs ED's own sight view |
| Outside view from the pilot seat | Independent, aimed sight picture: goal B is possible |

Evidence, both in Saved Games: `Logs/dcs.log` (`PetrobrainSightTest`, Lua errors) and
`ScreenShots/petrobrain-sight-test-*`.
