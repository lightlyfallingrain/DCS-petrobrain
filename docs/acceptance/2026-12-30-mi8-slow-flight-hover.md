# 2026-12-30: Mi-8 slow flight and hover (DCS World video game add-on, BL-21)

Branch `feature/bl-21-mi8-mode1` at `7fe9b5b15`, Mi-8 instant action, 705 to 825 m AGL, SAU pitch and
roll on. One take, 1000 s, no hand-back. Raw data: `logs-2026-12-30/mi8-slow-flight/` (not committed).

## The user's words

> small bump at trim reset, stabilized fast

On the slow turns: "all felt fine."

> Very good flight behaviour.
>
> Only one observation, initial acceleration out of hover is very slow (same with Mi-24). The flight
> law could push the nose down more initially, -10 degrees or so (with Mi-24 as well).

## Flown

| Mission time | What | Result |
| --- | --- | --- |
| 121 to 156 s | Take, 111 km/h, trim 0.07 / 0.39 | Bank 6° at most, level after 6 s |
| 165 to 344 s | 100, 80, 60, 40, 25 km/h | Height within 2 m; settles 1 to 2 km/h slow from 60 down |
| 373 to 442 s | 30° right and left, 40 km/h | About 12 s, bank under 5°, no overshoot |
| 468 to 521 s | The same, 60 km/h | 14 to 16 s, bank 7° / 9° |
| 545 to 600 s | The same, 80 km/h | Bank 12° / 17°; speed 73 to 88 km/h, heading wanders 1 to 4° afterwards |
| 669 s | Trim reset at 120 km/h | Bank 3° at most, height within 0.2 m, heading within 1.2° |
| 796 to 846 s | 60 km/h to the hover | Stopped after about 20 s, then climbed 68 m at up to 4.7 m/s |
| 844 to 884 s | Hover hold | No drift, height within 0.3 m |
| 884 to 940 s | 45° right and left | About 9 s each, under 1° past |
| 944 to 975 s | 50 m up | 26 s, up to 3.9 m/s |
| 997 to 1040 s | 50 m down | 1.5 to 1.6 m/s, no overshoot |
| 1060 to 1095 s | Hover to 120 km/h | 33 s, nose 7.4° down at most, height within 3 m |

Rotor never below 95.3 %.

## Read from the trace

- **Slow start out of the hover.** Below 25 km/h the forward acceleration is 0.87 m/s², the nose 2.6°
  down (2.7° up in the hover). `speed_accel_cap_mps2` (2.4) is scaled by the low-speed schedule to about
  0.36 of its value. A nose 10° down is about 2.2 m/s². The same formula gives the Mi-24P about 0.5 m/s²
  (1.4 scaled).
- **Climb on entering the hover.** In forward flight the height goal hangs on the ground height stored at
  the take (`ol_gdatum` 1074 m); the ground below had risen to 1140 m. Under about 10 km/h the law drops
  that stored value and flies the goal above the ground right below, so he climbed the difference. The
  code is common to both aircraft.
- **Right pedal.** Pedal left fell to 0.05 in the climb on entering the hover and to 0.07 in the 50 m
  climb; 0.23 in the steady hover. Heading held within 2°. A heavier Mi-8 has less.

## Open

- Faster start out of the hover: built for the Mi-8, not yet flown; the Mi-24P is BL-B187.
- Height on entering the hover, decided: *"if player commanded barometric alt then keep it. If player
  commanded radar alt (default) then AGL as was flown."* The bench does both; barometric not yet flown.
- Speed and heading wander in turns at 80 km/h.
