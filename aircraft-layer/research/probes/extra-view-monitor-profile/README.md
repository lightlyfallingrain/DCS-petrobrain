# Extra-view monitor profile test

DCS World video game add-on: simulated aircraft only. Probe, not pipeline code.
Background: `../../2026-12-27-shkval-tv-camera-and-image-export.md`.

**Outcome: route dropped.** Extra 3D views can be drawn, but a view that is fixed to the helicopter also locks the
player's own head movement and zoom.

**Question:** can a DCS monitor profile draw an extra 3D view with its own narrow field of view, direction and position?

**Changes:** two files in Saved Games (a monitor profile and a stage-message hook). The DCS installation is not touched.

The setting names come from `Visualizer.dll` 2.9.32.30490. `useAbsoluteFOV`, `useAbsoluteAnglesShift`, `FOV` and `viewDx`
also appear in forum users' profiles, apparently in radians. `eye_shift` is in metres and negative is left: the game's
`Stereo.lua` uses -0.032 for the left eye and 0.032 for the right.

## Round 1 result (2026-12-27, Mi-24P, 3840x2160)

**Extra 3D views work.** Smooth in turns, frame rate normal (pilot's report).

- Position: with `eye_shift = -2` both views were clear of the fuselage. Exact distance and side not measured.
- Direction: `viewDx` works. `math.rad(-30)` appears to turn the view **right**, judged from one banked-turn screenshot.
- Head: all views follow the pilot's head in yaw and pitch, despite `useAbsoluteAnglesShift = true`.
- Zoom: no view zoomed, **including the main view** (pilot's report). Exact field of view not measured.

## Round 2 result (2026-12-27, stopped during the head stage)

All small views set `useAbsoluteCockpitPositioning = true`; it is undocumented and no shipped profile uses it.

- The small views stayed fixed, but **the main view stopped following the head too**: it is still straight ahead in the
  head-stage screenshot, and the pilot reports that head turning did not work.
- `useAbsoluteAnglesShift` true or false made no visible difference.
- Not reached: head movement, zoom, helicopter turn.

## Round 3 result (2026-12-27): negative

The main view set all three `useAbsolute...` flags to `false` explicitly. **It still had no zoom and no head movement**
(pilot's report). Setting the flags per view therefore does not keep the main view free. The mechanism is unknown.

No screenshots exist and the log was replaced by later DCS starts, so what the small views did is not recorded.

| View (left edge) | Fixed position | `eye_shift` | `viewDx` |
|---|---|---|---|
| Top | yes | -2 | 0 |
| Middle | yes | -2 | +30° |
| Bottom (control) | no | none | 0 |

## Run

1. Quit DCS. `python3 view_test.py install`
2. In DCS: Options > System > Monitors = **Petrobrain view test**. Let DCS restart. Note the old value (`1camera`).
3. Fly the Mi-24P from the pilot seat, single-player, in daylight, with something recognisable ahead. Follow the
   on-screen stages (about 2.5 minutes).
4. Set Monitors back to the old value, quit DCS, `python3 view_test.py restore`.

If DCS does not start: in `Saved Games/DCS/Config/options.lua`, set `["multiMonitorSetup"]` back to `"1camera"`.

Evidence, both in Saved Games: `Logs/dcs.log` (`PetrobrainViewTest`) and `ScreenShots/petrobrain-view-test-*` (round 2: `-r2-`).
