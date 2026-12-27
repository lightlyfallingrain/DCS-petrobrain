# Shkval TV image, and getting an extra camera's picture into Python

DCS World video game add-on: simulated aircraft only; nothing here controls real hardware.

**Date:** 2026-12-27
**DCS version:** 2.9.32.30490 (`autoupdate.cfg`)
**Method:** static read of the installed Lua, shaders and DLL symbol names. Nothing was run in the game.
**Paths:** relative to the DCS install; `KA` = `Mods/aircraft/Ka-50_3/Cockpit/Scripts`, `MI8` =
`Mods/aircraft/Mi-8MTV2/Cockpit/Scripts`, `MI24` = `Mods/aircraft/Mi-24P/Cockpit/Scripts`.

## Questions

1. Is the Ka-50 Shkval picture a camera rendered into the TV instrument, or something else?
2. Could we add such a camera, render it off-screen and read the image from Python?

## 1. How the Shkval picture is made

It is a second 3D camera rendered to a texture. The camera belongs to a simulated gimballed sensor, not a fixed
nose view. The chain is assembled from the evidence below, not observed running.

```
avSHKVAL_V sensor (C++: gimbal, zoom, slew, lock)
   -> scene drawn again from its camera -> off-screen texture (mfd0)
   -> SHKVAL page: textured quad + 2D symbology
   -> baked to one texture -> cockpit TV, HUD-only view, exported viewport
```

| Step | Evidence | Class |
|---|---|---|
| Sensor device | `KA/device_init.lua:134` creates `Ka50::avSHKVAL_V`; `KA/Devices_specs/SHKVAL_V.lua` holds base angle 23°/7 (about 3.3°), zooms 1 and 23/7, slew and scan rates | read |
| Sensor supplies a camera | `CockpitKa50.dll` references `avTVSensor` (`fill_camera(Graphics::Camera&)`, `get_camera_position`, `zoom_in`, `roll_stabilize`) | symbols |
| Separate scene render | `SceneRenderer.dll`: `MFDModule`, `MFD_TV` (beside `MFD_FLIR`, `MFD_NVD`); `Config/graphics.lua:445` `MFD_render_params` | symbols, read |
| Texture link | `KA/device_init.lua:710` passes render id 1; `Scripts/Export.lua:1501` calls `mfd0` the "full SHKVAL screen" | read |
| Picture and symbology | `KA/SHKVAL/SHKVAL_base_page.lua` draws material `render_target_1`; `SHKVAL_page.lua` adds the overlay | read |
| Final output | `KA/SHKVAL/SHKVAL_init.lua` purpose `BAKE`; `KA/SHKVAL/BAKE/` redraws it for HUD-only view or a `Shkval`/`LEFT_MFCD` viewport | read |

- A Lua "viewport" only places the finished picture on the monitor; it does not define the camera.
- Target lock appears to query simulation objects, not pixels (`search_handler(ISceneObject)`,
  `isHiddenByBuilding`). Inferred from symbols.
- **Mi-24P differs:** the 9K113 page (`MI24/9K113_CAM/`) uses the `AUXILLARY_SIGHT` purposes and no
  `render_target_N`. Probably a full-screen view, so do not assume a readable sight texture. Inferred.

## 2a. Adding a camera

`MI8/GunCamera/init.lua` defines a camera in plain Lua: `render_target = 0` (`mfd0`) and
`camera = {pos, elevation, fov}`. It is registered as the indicator `ccGunCamera` (`MI8/device_init.lua:475`), whose
class is in the shared `bin/CockpitBase.dll`, not the Mi-8's own DLL. The Mi-24P can therefore probably load it with
one added `device_init.lua` entry. Untested.

- No way to steer the camera in flight was found in the Lua config. Following a gaze may need native code.
- Recording mode: the Mi-8 has a `gunCamera` option (off, tracks only, on; `Mi-8MTV2/Options/optionsDb.lua:18`), and
  `CockpitBase.dll` lists `gun_cam_start`, `gun_cam_end` and `shots_per_second`. It may render only while the guns
  fire.
- The Mi-24P moving map already uses render id 1 (`MI24/device_init.lua`, `ccMapDisplay_Mi24`), so a new camera
  needs another target.
- It means editing the module's cockpit scripts: against this project's read-only rule for the DCS install, may fail
  multiplayer integrity checks, and may be overwritten by updates.
- It costs an extra scene render.

## 2b. Reading the image from Python

| Route | Finding |
|---|---|
| Screen capture of an on-screen viewport | Most likely to work. Needs no DCS export call; the picture must be visible on a monitor. |
| `LoSetSharedTexture("mfd0")` and shared memory | Documented in `Scripts/Export.lua:1488-1505` (BMP layout). `API/Sim_ControlAPI.md:567-571` lists it as not available in hooks. Whether `Export.lua` can still call it is unknown. |
| `Sim.makeScreenShot(name)` | Documented; takes a name, not a camera. Stills only. |
| Hooking the graphics driver | Fragile and an integrity-check risk. Not recommended. |

A binary search cannot settle the shared-texture question: `DCS.exe` is packed, and known-good names such as
`LoGetSelfData` are not found either.

## Long-term use cases (owner, 2026-12-27)

Goals, not accepted scope. **Both need a camera that can be aimed in flight**, which the Lua config above does not
show. That is the first thing to settle.

### A. Eye and optic simulation from what DCS actually renders

Owner's idea: render a small, narrow-FOV image, capture it at a low rate and only when needed, then find targets with
edge, colour and contrast filters.

- Gain: real foliage, haze, light, smoke and camouflage, which the visibility model only approximates.
- Suggested first form: *confirm*, not *search*. The existing model picks a candidate and its expected position; the
  image only answers whether something there stands out from its background. Much simpler than open detection.
- The image can only remove or weaken a detection. The expected position must not leak to the crew as knowledge.
- Match the optic: FOV and pixels per degree must represent the eye, binoculars or sight, or the result measures the
  render settings instead.
- Without aiming, a fixed camera still serves calibration: point the aircraft at the target.
- **Filter test, 2026-12-27** (`probes/sight-image-filters/`): on three screenshots, *confirm* looks workable and
  *search* does not. With filters and pass marks taken unchanged from the wide 9K113 picture, all 5 units in the narrow
  picture passed, against about 4% of random empty spots. Searching near trees gives too many false alarms.
- **Blocked by two things, not by the filters:** no separate picture while the pilot flies (probes 2 to 6), and the
  expected position must be right to about 8 px in a 2000 px wide picture, while the sight direction can be up to 1.5°
  off (see B). Paused until a picture source exists.

### B. Own 9K113 sight picture without parking the controls

Owner's idea: copy the look of the CPG view so that Petrovich can keep flying in mode 1.

- `2026-11-12-mi24p-cpg-view-gate-investigation.md` found ED's own view cannot be opened unparked. A separate camera
  does not open that view, so it avoids the gate. This is that note's "Option C": the slew commands work from the
  normal operator view and only the eyepiece picture is missing.
- Known: ED's sight camera offset is in plain Lua, `camera_x/y/z = 5.1, -1.38, 0.44` (`MI24/Devices_specs/9K113.lua`),
  and the reticle and filter overlays are listed in `MI24/9K113_CAM/9K113_CAM_base_page.lua`.
- Pointing accuracy is the second obstacle. Cockpit args 555/566 are accurate only while the sight is being slewed and
  drifted up to 1.5° in a hold (`2026-11-14-9k113-mark-staleness-hand-hold.md`); 874/876 echo the demand, not the
  head. Our picture could therefore point elsewhere than the real sight.
- Consequence: usable for looking and searching before it is trustworthy for aiming or missile guidance.
- Needs a smooth frame rate, unlike A. Showing it inside DCS needs no Python round trip.

## Open

- Shkval camera mount position: not found in the module's cockpit Lua. `CockpitKa50.dll` is packed and was not
  unpacked.
- How the baked texture reaches the TV glass (`SHKVAL-CENTER/DOWN/RIGHT` connectors place it; the rest is compiled).
- **Probe 1:** call the shared-texture functions from `Export.lua` in the Ka-50 and check whether Python receives an
  image. Changes no installed game files.
- **Probe 2, done, negative:** `ccGunCamera` loads in the Mi-24P but draws no picture, and the owner saw none in the
  Mi-8 either (`probes/mi24p-extra-camera/`). An added plain indicator does display in the Mi-24P cockpit, which use
  case B could use.
- **Probe 3, done, route dropped:** a monitor profile in Saved Games draws extra zoomed 3D views, clear of the fuselage,
  smoothly and at normal frame rate (`probes/extra-view-monitor-profile/`). They follow the pilot's head, and fixing them
  with `useAbsoluteCockpitPositioning` also locks the main view's head movement; its zoom was locked in rounds 1 and 3
  too. Switching the flags off for the main view did not help. Aiming in flight was not tested. A second
  or virtual monitor was considered and not pursued: the owner expects no difference and wants an independent view.

### What an independent, Shkval-like view needs

Static read, 2.9.32.30490; nothing run. An independent view has two parts:

| Part | Ka-50 Shkval | Mi-24P |
|---|---|---|
| Aimed sensor that supplies a camera | `Ka50::avSHKVAL_V`, on the shared `avTVSensor` | **Present:** `Mi24::av9K113` appears to build on the same class; `CockpitMi24.dll` imports its constructor and `fill_camera` |
| Indicator that draws the camera to a texture | `Ka50::ccSHKVAL_V`, compiled in the Ka-50 module | **None found.** `Mi24::cc9K113` has no render target |

- The Mi-8 cargo camera has the same structure (`Mi8::avCargo_Camera`, `Mi8::ccCargo_Camera`), also module-specific.
- Among the shared loadable classes in `CockpitBase.dll`, `ccGunCamera` is the only camera-type indicator found.
- **Probe 4, done, negative** (`probes/mi24p-sight-display/`): a plain `ccIndicator` linked to the 9K113 device loads,
  but no render target shows the sight picture while the sight is in use. The shared classes do not draw it.
- **Probe 5, done** (`probes/mi8-camera-plugin/`, three flights in the Mi-8):
  - **Positive:** a plain-Lua plugin in Saved Games attaches to an aircraft with `add_plugin_systems`, as the NS 430
    does. Its Lua device and its panel run in the cockpit without changing any game file. Tried only in the Mi-8.
  - **Negative:** the Mi-8's compiled cargo camera can be created from the plugin but draws no picture, also with
    powered instruments and after 12 switch-on commands.
- **Probe 6, done, route dropped** (`probes/camera-blink/`): borrowing the player's own view for a moment.
  `LoSetCameraPosition` is ignored in the F1 view. It works after switching to the F11 free camera, but the switch there
  and back takes at least 62 ms and is too visible (pilot's report), and only 3 of 8 screenshots caught the right view.
- **Monitor profile views at runtime** (static read): no script way found to change them in flight; the option needs a
  restart. `SceneRenderer.dll` has `addAuxViewport`, `updateAuxViewport` and `removeAuxViewport`, internal compiled
  functions for which no Lua access was found.
- **Conclusion:** no practical way to an independent view in the Mi-24P was found. What remains is a compiled module of
  our own. A plugin would be a place for it without touching the Mi-24P, but it is still not recommended (no ED
  developer kit, breaks with updates, integrity checks).
- The Mi-24P mirrors are an extra view configured in `MI24/mainpanel_init.lua` (`mirrors_data`), but no field for zoom
  or in-flight aiming was found.

### Prior art: DCS Control (native engine module), 2026-12-28

Source read: `github.com/NIGos/dcs-control` at `c219055` (2026-12-27). Static read of its code and docs; nothing run.
**GPL-3.0:** incompatible with this project's licence. Ideas and facts only, no code. Its bundled Quad-Views-Foveated
(mbucchia) is MIT.

| Finding | Evidence | Meaning for us |
|---|---|---|
| A native DLL runs inside DCS with no install change: `Saved Games/Scripts/Hooks/*.lua` calls `package.loadlib` on a DLL in Saved Games | `native/dcsqvcull/lua/DcsQvCull.lua` | "Compiled module of our own" has a working, delivered precedent. Integrity check: users report it passes; not guaranteed |
| Update robustness is a large subsystem: functions found by byte pattern and verified, not by address; hot-reloadable payload behind a stable loader | `docs/ROBUSTNESS.md`, `src/vis_xr.h`, `src/loader_api.h` | The maintenance cost of that route is real and ongoing (about 28 MB of C++ in that repo) |
| Render-graph facts: sensor views (TV/FLIR/NVD) are their own SceneRenderer views, drawn on alternate frames before the main viewports; each view's camera is a per-view constant buffer (`b7`, 0x970 bytes) | `src/gb_rec.h`, `src/cockpit_ipd.h` | Agrees with section 1. Rewriting `b7` moves a view on the GPU only: culling keeps the old camera. They use it only for small lateral shifts, so it cannot aim a view elsewhere |
| **Aimed views exist in VR.** DCS takes every view's pose and FOV from OpenXR `xrLocateViews`. A layer that changes the answer makes DCS render that direction, culling included. With Quad Views DCS renders four views; the two narrow focus views can point anywhere | `src/pose_sweep.h` (rotated poses, "same culling, LOD and streaming"); `tools/rig/capture-layer/simgaze.h` (scripted focus direction) | Direct fit for use cases A and B, up to two independent narrow cameras |
| **Pixels can be read out** by an OpenXR layer: it copies each projection view's image to disk on demand | `tools/rig/capture-layer/rigtap.cpp` | Closes question 2b for this route without `LoSetSharedTexture` |

- **Catch:** VR only. DCS must run through an OpenXR runtime with a headset (an untracked one still renders). In the
  monitor view with head tracking none of this applies. DCS Control has no monitor-mode aimed view either; it never
  touches `addAuxViewport`.
- A VR form of A/B would be an OpenXR layer of our own, built on the MIT Quad-Views-Foveated: request quad views, give
  the player the periphery at full resolution, aim the focus pair from the simulated sight or eye direction, do not
  composite it, and read its pixels. No DCS binary patching, so no engine signatures to track. Not designed or tested.
- **Not applicable:** the owner flies on a monitor with TrackIR (2026-12-28). Conclusion above unchanged.
