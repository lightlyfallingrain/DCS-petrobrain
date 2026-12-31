# 2026-12-31 Lua scan goals

The user wants Lua rules to choose scan goals and the checked Python API and DCS Lua to execute the scan.

| Spoken request | Goal chosen in Lua |
| --- | --- |
| O’clock | Left and right azimuth limits relative to aircraft boresight |
| Left, right, ahead | Left and right azimuth limits relative to aircraft boresight |
| North, northeast and other compass directions | Left and right compass limits in a world frame |
| Numeric bearing | World-relative azimuth limits one clock sector wide, centered on the exact bearing |
| Boresight | HUD-relative azimuth and vertical limits |
| Mark | Ground point and scan radius |

The [shipped scan rules](../../body-layer/config/rules/scans.lua) currently pass directional labels to Python. Mark scan already resolves the ground point and default radius in Lua before calling the point-scan action. Existing compass scans keep their world direction as the aircraft turns, and a numeric bearing command currently selects the nearest named compass sector.

## Confirmed decision

**U1 Answered.** “Scan bearing 320” requests a 30° world-relative sweep from 305° to 335°, centered on 320°. Apply the same width around other numeric bearings, wrapping through north as needed.

**U2 Answered.** After callers use generalized actions, remove the superseded command-specific Lua API and its obsolete Python code. Apply this to scans, formations, marks, waypoints, and other equivalent Lua migrations from December 30–31. Preserve the execution mechanisms and spoken commands that those APIs serve.
