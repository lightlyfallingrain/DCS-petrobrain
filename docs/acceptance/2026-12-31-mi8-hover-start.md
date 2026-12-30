# 2026-12-31: Mi-8 start out of the hover (DCS World video game add-on, BL-21)

Branch `feature/bl-21-mi8-mode1` at `ea98636c9`, Mi-8 instant action, about 800 m AGL, SAU pitch and
roll on. One take, no hand-back. Raw data: `logs-2026-12-31/mi8-hover-start/` (not committed).

## The user's words

> Everything good. Mi-8 flight is approved.

## Flown

| Mission time | What | Result |
| --- | --- | --- |
| 136 to 164 s | Hover to 120 km/h | Nose 10.3° down, 117 km/h after 23 s, height within 2 m |
| 166 to 202 s | 120 km/h to the hover | Height within 10 m, climbing back at 1.4 m/s at most; heading 8° left, then back |
| 207 to 257 s | Hover to 40 km/h and back | Nose 9.5° down, no overshoot, height within 1 m |
| 262 to 302 s | Start to 120 km/h, stop called after 4 s | Peak 31 km/h, at rest about 20 s after the call |
| 337 to 350 s | 1900 m barometric commanded in the hover | Climbed 19 m at up to 2.3 m/s |
| 350 to 434 s | 100 km/h, then into the hover, barometric | Height within 4 m of 1900 m; heading 10° left while braking, then back |

Rotor never below 95.5 %.

## Not shown by this flight

The ground under the barometric run was nearly level, so it does not tell barometric from radar height.
The bench does, over ground rising 60 m
(`test_entering_the_hover_keeps_the_commanded_height_reference`).
