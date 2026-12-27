# Camera plugin test (Mi-8, step 1)

DCS World video game add-on: simulated aircraft only. Probe, not pipeline code.
Background: `../../2026-12-27-shkval-tv-camera-and-image-export.md`.

**Idea:** the NS 430 attaches to other aircraft with `add_plugin_systems`, without changing their files. A plugin in
Saved Games could do the same and create a camera that ED already compiled: the Mi-8's cargo camera
(`Mi8::avCargo_Camera` and `Mi8::ccCargo_Camera`, sensor and display like the Shkval).

**Questions for step 1, in the Mi-8:** does DCS load such a plugin from Saved Games, and does the cargo camera draw a
picture? Step 2 (the same in the Mi-24P) only makes sense if both are yes.

**Changes:** the folder `Mods/tech/PetrobrainCameraPlugin` and one hook, both in Saved Games. The DCS installation is not
touched. The plugin adds nothing in aircraft other than the Mi-8. Single-player only while installed.

Known doubts: no key binding or other use of the cargo camera was found in the Mi-8's Lua, so it may be unfinished. An
unexpected use of the class can crash DCS.

## Flight 1 (2026-12-27, DCS 2.9.32.30490, parked, aircraft appears unpowered): plugin yes, camera open

- **DCS attaches a plugin from Saved Games:** its Lua device ran and its panel showed in the cockpit and the HUD-only
  view. No game file was changed, and no `IC fail` was logged.
- **The compiled camera could be created from the plugin:** Lua received a device with `SetCommand`,
  `performClickableAction`, `listen_command` and `listen_event`. No crash, no error.
- **No picture:** all four boxes black. In the HUD-only view the OWN CAMERA label was drawn but its picture was not.
  The picture hangs on the game's `tv_control` controller, so the camera probably reports itself as off. Inferred.
- Not conclusive: without electrical power a camera may stay off. Repeat in the air with engines running.

## Flight 2 (2026-12-27, flying, instruments powered): still black

Same version. All boxes black in the cockpit, so missing power does not explain it. No screenshot in the HUD-only view.
The screenshots do not show cargo on the hook.

## Flight 3 (2026-12-27, instruments powered, on the ground): no picture, route dropped

The plugin sent 12 commands to its own camera, one every 5 s: electro-optical on/off (87), radar on/off (86) and the
generic cockpit buttons 3001 to 3010. All 12 are in `dcs.log` without an error. No box changed, and in the HUD-only view
the OWN CAMERA picture was still not drawn. No way was found to switch the camera on; that it cannot be is not proven.
Step 2 (Mi-24P) is not done.

## Run

1. Quit DCS. `python3 camera_plugin_test.py install`
2. Fly the **Mi-8** from the pilot seat, single-player, daylight. Follow the on-screen stages (about 2 minutes).
3. If DCS crashes: `python3 camera_plugin_test.py install --panel-only` and fly again.
4. Quit DCS, `python3 camera_plugin_test.py restore`.

| Result | Meaning |
|---|---|
| No panel, no `PetrobrainCameraPlugin` lines from the cockpit in `dcs.log` | DCS does not attach the plugin |
| Panel, all boxes empty | The plugin works; the cargo camera draws nothing |
| Outside view in a box or in OWN CAMERA | The camera works from a plugin: go to step 2 |
| Crash only with the own camera | The class cannot be created this way |

Evidence, both in Saved Games: `Logs/dcs.log` (`PetrobrainCameraPlugin`, `PetrobrainCameraPluginStages`, Lua errors) and
`ScreenShots/petrobrain-plugin-test-*` (flight 3: `-r3-`).
