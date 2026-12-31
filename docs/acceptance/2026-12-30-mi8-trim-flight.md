# 2026-12-30: does trim help Petrovich in the Mi-8? (DCS World video game add-on, BL-21)

Flown version `158027108` plus a trim-press testing aid (not merged), continuous cyclic law, bank aim 22°,
about 780 to 890 m AGL, 170 to 175 km/h, SAU pitch and roll on, stick trimmer option "joystick without
springs and FFB". Raw data: `logs-2026-12-30/mi8-trim-flight/` (not committed).

## The user's words

> Should press trim when desired attitude is established.

> Trim is only useful when attitude *changes*

> SAU seems to take some time to settle to current values

> leave trim out, the current flight performance is good enough without it.

If trim is ever used: only with the trimmer option "joystick without springs and FFB"; with any other,
Petrobrain's trimmer use is to be disabled.

## Result: Petrovich does not press trim

| | No trim | Trim held through the change |
| --- | --- | --- |
| Stick frozen in a right bank, 8 s | 22° to 26° (twice, once in a climb) | 23° to 26° |
| Stick frozen after levelling, 8 s | 3.5° of drift | 3.6° of drift |
| Level stick settled after | about 16 s | about 12 to 16 s |

- One or two runs of each. No press moved the stick or jolted the aircraft.
- The SAU settles over about 15 to 20 s after an attitude change. Once settled, a still stick held a
  22° bank within 0.6° for 7 s. The law's small corrections hold the bank meanwhile.
- The offset DCS adds to each write is the player's own trim: 0.46 in roll before, 0 after a trimmer reset.
- Pressing works through the cockpit button (device 16, command 3031, argument 184) and through key
  command 957 with value 1 (958 releases); 957 without a value does nothing.
