# AC-9 Gazelle implementation review

**Reviewer · APPROVED · a15d54a1b1d26de7e9bc130e0d57683c7e8068c0**

## Resolved finding

- The normal capture `--help` describes DCS intercom, simulated flight radio, and saved Gazelle joystick buttons 1–32 in both seat profiles. Confirmed the rendered help and checked the follow-up diff. The correction changes help text and the implementation handoff. The prior behavior review still applies.

## Verification

- U1 follows the native seat through Lua, collector TCP and the PTT API. The collector loopback exercises reversed pilot/copilot bindings, crew and matching flight playback before a press, and disconnect revocation. The body route continues to latch the ownship type even without an equipment profile. Flight registration and reply tests cover each simulated radio label. The Mi-8 and Mi-24P trigger paths and cockpit gates passed focused regression checks.
- U2 uses a bounded parser for saved device data and guarded WinMM polling. The regressions cover buttons 1 and 32, identifier disagreement, chords, ambiguous devices, slot replacement and stale results across seat changes. Real capture-loop tests cover null, token changes and channel switches, with release and a fresh call afterward. The accepted-items ledger passed.
- Independent changed-path checks passed for aircraft (67) and body (54) at `8025f964b`, and for audio (36) at both revisions, including format, lint, types and collection. Lua 5.1 syntax and Git whitespace checks passed. Native Windows and live DCS profiles, VR focus, seat changes, pause, and audible conversation remain unverified. The Windows ABI and registry layout were compared against the published references. [Microsoft JOYCAPSW](https://learn.microsoft.com/en-us/windows/win32/api/joystickapi/ns-joystickapi-joycapsw) · [FreeGLUT WinMM lookup](https://github.com/freeglut/freeglut/blob/master/src/mswin/fg_joystick_mswin.c#L118)

Next action is performance and security review.
