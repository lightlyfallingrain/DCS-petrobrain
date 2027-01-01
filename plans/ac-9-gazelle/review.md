# AC-9 Gazelle implementation review

**Reviewer · APPROVED · 7975271095696e67b89b3db4aaf0cdd1f94b91e1**

## Resolved findings

- Capture checks the Gazelle press identity after the recorder stops and before submission. An ordinary release preserves the identity and the selected channel. The worker changes the identity after a detected focus, seat or mapped-device loss or a new press, including a complete press and release between audio polls. A stale release drops the clip. Legacy releases retain their original HTTP polling cadence and channel latch.
- Saved profile discovery reads entries incrementally and stops upon seeing the 257th entry. The regression counts entries consumed. File size, nesting and resolved path checks remain in effect.
- The normal capture `--help` describes DCS intercom, simulated flight radio, and saved Gazelle joystick buttons 1–32 in both seat profiles.

## Verification

- U1 follows the native seat through Lua, collector TCP and the PTT API. The collector loopback exercises reversed pilot/copilot bindings, crew and matching flight playback before a press, and disconnect revocation. The body route continues to latch the ownship type even without an equipment profile. Flight registration and reply tests cover each simulated radio label. The Mi-8 and Mi-24P trigger paths and cockpit gates passed focused regression checks.
- U2 uses a bounded parser for saved device data and guarded WinMM polling. The regressions cover buttons 1 and 32, identifier disagreement, chords, ambiguous devices, slot replacement and stale results across seat changes. Real capture-loop tests cover null, token changes and channel switches, with release and a fresh call afterward. The accepted-items ledger passed.
- Independent changed-path checks passed for aircraft (67) and body (54) at `8025f964b`, with audio (36) confirmed again at `a15d54a1`. At this revision, aircraft (56) and audio (41) changed-path checks passed, including format, lint, types and collection. Lua 5.1 syntax and Git whitespace checks passed. Native Windows and live DCS profiles, VR focus, seat changes, pause, and audible conversation remain unverified. The Windows ABI and registry layout were compared against the published references. [Microsoft JOYCAPSW](https://learn.microsoft.com/en-us/windows/win32/api/joystickapi/ns-joystickapi-joycapsw) · [FreeGLUT WinMM lookup](https://github.com/freeglut/freeglut/blob/master/src/mswin/fg_joystick_mswin.c#L118)

Next action is performance and security re-review.
