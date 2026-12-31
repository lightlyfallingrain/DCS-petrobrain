# 2026-12-31 Lua scan goals

The user wants Lua rules to choose scan goals and the checked Python API and DCS Lua to execute the scan.

| Spoken request | Goal chosen in Lua |
| --- | --- |
| O’clock | Left and right azimuth limits relative to aircraft boresight |
| Left, right, ahead | Left and right azimuth limits relative to aircraft boresight |
| North, northeast and other compass directions | Left and right compass limits in a world frame |
| Boresight | HUD-relative azimuth and vertical limits |
| Mark | Ground point and scan radius |

The [shipped scan rules](../../body-layer/config/rules/scans.lua) currently pass directional labels to Python. Mark scan already resolves the ground point and default radius in Lua before calling the point-scan action. Existing compass scans keep their world direction as the aircraft turns, and a numeric bearing command currently selects the nearest named compass sector.

## Open decision

Confirm whether a numeric “scan bearing 320” still selects the nearest named compass sector or centers its world-relative sweep on exactly 320°.
