# AC-9 Gazelle implementation review

**Reviewer · NEEDS REVISION · 8025f964b9dec236fc62279856b47b46fc0ad090**

## Required finding

- **Low · Capture help describes only the Mi-24P.** `audio-adapter/src/audio_adapter/capture.py:21` limits the `--ptt dcs` description to arg 738 and line 96 describes only intercom. `PYTHONPATH=src .venv/bin/python -m audio_adapter.capture --help` reproduces both descriptions on the normal entry point. Align help with the aircraft intercom and flight radio paths and the Gazelle saved-binding instructions, then recheck the rendered help.

## Verification

- U1 follows the native seat through Lua, collector TCP and the PTT API. The collector loopback exercises reversed pilot/copilot bindings, crew and matching flight playback before a press, and disconnect revocation. The body route continues to latch the ownship type even without an equipment profile. Flight registration and reply tests cover each simulated radio label. The Mi-8 and Mi-24P trigger paths and cockpit gates passed focused regression checks.
- U2 uses a bounded parser for saved device data and guarded WinMM polling. The regressions cover buttons 1 and 32, identifier disagreement, chords, ambiguous devices, slot replacement and stale results across seat changes. Real capture-loop tests cover null, token changes and channel switches, with release and a fresh call afterward. The accepted-items ledger passed.
- Independent changed-path checks passed for aircraft (67), audio (36) and body (54), including format, lint, types and collection. Lua 5.1 syntax and Git whitespace checks passed. Native Windows and live DCS profiles, VR focus, seat changes, pause, and audible conversation remain unverified. The Windows ABI and registry layout were compared against the published references. [Microsoft JOYCAPSW](https://learn.microsoft.com/en-us/windows/win32/api/joystickapi/ns-joystickapi-joycapsw) · [FreeGLUT WinMM lookup](https://github.com/freeglut/freeglut/blob/master/src/mswin/fg_joystick_mswin.c#L118)

Next action is to correct capture help and review the rendered output.
