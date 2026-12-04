# BL-B154 Stage 0 measuring flight, flown through the debug API (2026-12-04)

DCS World video game add-on; the simulated Mi-24P. Branch `feature/bl-b154-one-law` (main's debug API merged in at
`1adb4630`), today's law flying (`law=rules`). Flown by the main loop through `body-layer/tools/dbg.py`; the user
started the mission and watched. Trace (every estimator step, ~26 per second, 52,106 lines, 171 MB, not committed):
`docs/acceptance/logs-2026-12-04/bl-b154-stage0-debug-trace.jsonl` in the repo root. Mission time below in s.

## The user's words, verbatim

- *"unpause one-law. There were measurements to fly, now you have a tool to fly them."*
- After the 45° turn upset and A3: chose to carry on with D, F and G at 200 km/h and slower, accepting the hold's
  rough hand-back (option b).
- At ~1590 s, the aircraft at 1300 to 1900 m AGL after relative climbs: *"you are very high, descend to 500 m to get
  reliable data"*
- At ~1972 s: *"unrecoverable flight, I stopped the mission"*
- Afterwards, on the high runs: *"\"The two from a climb at 150 km/h were at 730 to 1300 m AGL,\" -> consider 730 AGL
  ok"*

## What was flown

| Item | Flown | Where (AGL) |
|---|---|---|
| (b) written steps ±0.05, all four controls, 1 s each, 5 s apart | 150 km/h at 119-160 s; 250 km/h at 231-271 s | ~700 m |
| (c) the same in a 45° turn | **not flown**: today's law upset in the turn itself (below) | |
| (a) collective +0.3 for 3 s | 250 held (510.8 s), 250 law countering (587.9 s), 275 held (653.8 s, diverged) | ~700 m |
| (d) collective −0.3 / −0.6 for 3 s, stick held | 150 level ×2 each (1246, 1266, 1308, 1348 s); 150 out of a climb (1393 s at ~730 m, counts; 1433 s at ~1020 m, too high); 200 level (820.9, 840.3 s); 200 out of a climb (1689, 1744 s); 250 level −0.3 (472.1 s, the sign slip below), −0.6 (1831.6 s); 250 out of a climb −0.3 (1870.2 s), −0.6 (1926.3 s, ended the flight) | 500 to 700 m unless noted |
| (f) +0.4 over 4 / 2 / 1 s, law on the stick | 899.8, 920.0, 937.3 s | ~690 m |
| (g) lift −0.65 until engines < 82 %, then +0.4 over 4 / 2 / 1 s | 996.2, 1074.6, 1146.7 s | ~580 m at the raise |
| (e) wind leg | not flown | |

Void: two "climb" runs at 200 km/h at 1518 and 1558 s (collective on its stop / descending, at ~1300 m).

## Observations (main loop's reading of the trace; not yet checked further)

**Axis signs, measured from block B's ±0.05 steps** (corrects the first version of these notes, which had the
stick's direction backwards): in the written-command domain **pitch + = aft stick, nose up** (+1.3 to +1.4 °/s
pitch rate per +0.05), roll + = roll right, pedals + = yaw right, **collective + = down** (inverted). So a pitch
command of −1.0 is the stick on its **forward** stop.

1. **Collective sign.** In the written-command domain the collective is inverted (`SIGN.collective = -1`): the first
   "raise" (472.1 s) was a lowering of 0.3 at 250 km/h. Kept as (d) data; the scripts work in lift terms after it.
2. **45° turn, today's law (321-356 s), no debug hold or pulse running.** "turn left" at 200 km/h: bank overshot to
   57°, then the stick went to its **forward** stop for ~2 s and the nose still rose to +40°, airspeed 200 → 88 km/h in ~4 s, nose through −29°,
   slip angle to 38°; recovered by 356 s.
3. **(a) at 275 km/h, stick held (653.8 s): the bare aircraft diverges in pitch.** Pitch rate 0 → 12 → 32 → 47 °/s
   in ~3.5 s, nose +67° as the hold ended; at 250 km/h the same raise built only to 4.5 °/s in 3 s. Today's law then
   put the stick on its forward stop and swung the nose to −51°, sink 21 m/s, rotor 83-105 %, 210 m lost before recovering.
4. **(f) and (g): rotor RPM barely moves.** A 0.4 raise at 200 km/h cost ~1 % rotor RPM at any pace (4, 2, 1 s),
   engines at 93 %; with engines spooled down to ~79 % the same raises also cost ~1 %, because the descent had driven
   the rotor to 97.7 % and the raise ends at lift −0.25.
5. **The hold's hand-back is abrupt, and today's law answers it with full stick.** While a hold runs the law keeps
   integrating; when it ends the law's own output returns at once (only `write_outputs`' 4 /s rate limit between).
   Every hand-back gave a 5-10° pitch jolt. Fixed afterwards: a hold now hands back over 1 s (`release_s`).
6. **The flight ended at the last (d), 250 km/h, out of a climb, −0.6, stick held (1926.3 s).** It started with the
   collective already at lift 0.98 (a climb at 250 km/h needs nearly all of it). During the hold the nose fell
   −7.5 → −18.6° (−4 °/s), sink 8 m/s. At hand-back (1930.3 s) the law put in full collective and briefly aft stick
   (+0.42), then drove the stick to its **forward stop** within ~2 s and held it there; the nose still came up:
   pitch rate +21 → +28 °/s, nose +76°, airspeed 259 → 47 km/h -- the bare aircraft's pitch-up at speed with full
   collective (as in 3.), which full forward stick did not stop; then nose down to −40°; then a stuck
   state from ~1944 s: IAS 16-22 km/h, nose −14 to −16°, bank −4 to −9°, collective 0.73-1.0, sinking 2-4 m/s, never
   resolving. The user stopped the mission.
