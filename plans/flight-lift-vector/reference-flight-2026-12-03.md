# Reference flights 2026-12-03: what the axes do to each other (BL-B150)

Petrobrain is a hobby add-on for the DCS World video game; the aircraft and its controls are
simulated. The user's account and reading rules: `docs/acceptance/2026-12-03-sortie-feedback.md`.
Logs (root checkout, git-ignored): `body-layer/logs/telemetry-axis-and-breaks/`.

Main-loop reading, not a plan. SAU off, about 28 samples/s. One step per cell, not repeated. Control
units are the logged arguments (-1..1, so full lever travel is 2.0). Pitch rate `q` + = nose up, roll
rate `p` + = right, yaw rate `r` + = right; pedal + = left.
"Per 1.0" = response divided by the input, read 1.5 s after the input was half in, with the other
controls still (3-10 s in most steps). Unusual attitudes and recoveries are left out.

## What was flown

| log | minutes 1, 2, 3 ... |
|---|---|
| 100, 150, 200, 250 | stick back, forward, left, right; pedal left, right; collective up, down; break left, right |
| 50 `trace1` / `trace2` | stick back ... right / pedal left ... break right |
| 300 `trace1` / `2` / `3` / unnumbered | stick back, forward, left / stick right, pedals / collective up, down / breaks |

Not usable as reference: 150 left break (nose -46°, sideslip 33°). 300 right break is an over-pull
(below). Not flown: the card's countered raise at 250, and collective in banks, climbs and descents.

## Coupling by pair

**Collective up, hands still**

| speed | nose rate per 1.0 | forward stick to cancel | right pedal to cancel | trim slope stick / collective |
|---|---|---|---|---|
| 50 | +5.6 | 0.09 | 0.37 | -0.06 |
| 100 | +9.2 | 0.10 | 0.21 | -0.15 |
| 150 | +8.0 | 0.16 | 0.28 | -0.12 |
| 200 | +9.1 | 0.22 | 0.24 | -0.10 |
| 250 | +11.4 | 0.29 | 0.23 | -0.23 |
| 300 | +12.5 | 0.25 | 0.27 | -0.28 |

- The "to cancel" columns are the ratio of two steps at one instant. They are not a flown counter.
- The law's `k_stick_from_collective` gives 0 / 0 / 0.02 / 0.08 / 0.12 / 0.13: none at 100 and below,
  about a tenth at 150, a third at 200, half at 250-300.
- Trim slope: quiet, near-level samples; speed and climb are mixed in. It agrees at 250-300 and is
  lower than the step at 150-200, so how much of the correction is lasting is not settled there.
- In the controlled segments (+28..+55 s) the pilot moves pedals -0.15..-0.35 per 1.0 of collective at
  every speed except 300 up, at 0 to +0.5 s. At 250, raising, the stick goes forward -0.28 per 1.0,
  0.5-1 s **before** the lever (n=31 overlapping samples from a few raises; levelling off from a climb
  may explain part of it). At 300 the stick pattern is noise.
- Roll: nothing at first, then left; -12 to -13 °/s per 1.0 after 3 s at all speeds from 50 to 300.
- Two phases at 250: a kick to about 8 °/s in 1.5 s, then (from about 3 s, with nothing done) a
  divergence to 23 °/s, 2.0 G, speed 232 -> 147.

**Collective down, hands still**

- Full lowering from level flight pitches the nose **up** at 150 and above: peak `q` about +2 / +5 / +8 °/s at
  150 / 200 / 250 (+3 at 300), lasting about 2-3 s, then it falls back through zero. At 250: -4° to
  +11°, speed -39 km/h over 7 s, G 0.57 then 1.33. At 100 almost nothing; at 50 slightly nose-down.
- It is not a fixed sign. Lowering 0.36 at 226 km/h from a steep climb (angle of attack about -10°),
  stick still, gave no nose-up (-0.1 ... -1.3). The starting state matters, as the user's rule says.
- `stick_ff_rate = -k_stick * u_c_rate` adds **aft** stick when the lever comes down. At 150+ from level
  flight that adds to the nose-up.
- The diagnosis says *"Lowering the collective pitches the nose down (the probe's mirror image)"*
  (`debug-2026-12-03-fast-break.md`, section 7). Not supported by these steps at 150+. Its plunge also
  had full forward stick, which is enough to explain the nose-down without it (inferred).

**Stick fore and aft** (`q` per 1.0)

| speed | aft | forward |
|---|---|---|
| 50 | 84 | 57 |
| 100 | 63 | 49 |
| 150 | 65 | 40 |
| 200 | 61 | 34 |
| 250 | 66 | 29 |
| 300 | 57 | 26 |

- The nose-up side **diverges** at speed and the nose-down side settles. Held aft step: 250 km/h
  29.6 °/s at 2 s, 49 at 3 s; 300 km/h 20.5, then 70.5. Held forward: steady at -9 to -14 from
  1.5 s at 200-300.
- G per 1.0 aft at 2 s: 0.5 / 0.8 / 1.8 / 2.4 / 3.3 / 3.1 at 50..300. A quarter of a stick unit is 0.8 G
  at 250 and 0.2 at 100.
- To roll: aft stick rolls left at once, 4-12 °/s per 1.0, from 100 km/h up (right at 50, at high angle of
  attack). Forward: right at first, then left. To yaw: small.

**Roll stick**: 60-80 °/s per 1.0 at all speeds, steady after about 1 s. To pitch: right drops the nose
3-14 °/s per 1.0 (most at 100), left lifts it 1-9. To yaw: small, under 5 at 100 and above in the first 2 s.

**Pedals** (`r` per 1.0, at 1 s): 43 at 50 down to 7-10 at 300. To roll: first **opposite** to the pedal (left
pedal rolls right, 5-15 °/s per 1.0 at 1 s), then reversed by 2-3 s at most speeds (dihedral). To pitch: under
5 at 100-300 in most cells (the 100 left-pedal step is 15, flown while still settling: unreliable).

## Level trim

| speed | stick | roll | collective | pedal | pitch |
|---|---|---|---|---|---|
| 50 | +0.29 | +0.29 | +0.05 | -0.07 | +1.5 |
| 100 | +0.28 | +0.22 | -0.08 | +0.11 | -0.5 |
| 150 | +0.25 | +0.13 | -0.14 | +0.17 | -0.8 |
| 200 | +0.17 | +0.08 | +0.02 | +0.15 | -3.3 |
| 250 | +0.07 | +0.02 | +0.34 | -0.02 | -6.8 |
| 300 | -0.09 | -0.05 | +0.89 | -0.22 | -10.3 |

Level at 280-290 takes 0.9-1.0 collective and leaves about nothing to raise.

## The breaks as flown

| | bank | nose | speed in -> lowest / highest | peak G | height lost to lowest | collective: at entry; range while banked |
|---|---|---|---|---|---|---|
| 250 L | 64 | -24..-8 | 231 -> 233 / 287 | 1.78 | 266 m | 0.37; -0.58..0.55 |
| 250 R | 80 | -26..-8 | 240 -> 240 / 281 | 1.83 | 254 m | 0.59; -0.09..0.65 |
| 200 L | 61 | -22..-5 | 184 -> 183 / 216 | 1.35 | 168 m | -0.05; -0.32..-0.01 |
| 200 R | 66 | -27..-3 | 184 -> 184 / 248 | 1.60 | 238 m | -0.08; -0.32..-0.04 |
| 150 R | 62 | -22..-2 | 146 -> 147 / 229 | 1.71 | 171 m | -0.10; -0.10..0.37 |
| 100 L | 49 | -35..-4 | 106 -> 108 / 202 | 1.41 | 165 m | -0.07; -0.17..0.13 |
| 100 R | 66 | -28..-2 | 95 -> 96 / 221 | 1.61 | 164 m | -0.07; -0.07..0.71 |
| 300 L | 60 | -21..-7 | 291 -> 280 / 296 | 1.53 | 161 m | 0.95; 0.13..0.95 |
| 300 R | 56 | -24..-6 | 285 -> 258 / 287 | 2.05 | 168 m | 0.97; 0.22..0.97 |

- Speed is kept or gained (300 aside). The nose never comes above the horizon while banked.
- At 200 and above the collective ends the turn at or below where it began, except for part of a
  raise at 250 left (0.37 -> 0.55). The large raise comes after rollout or as the bank comes off:
  250 left, bank 11°: -0.64 -> +0.68 in about 2 s at 285 km/h, peak 1.68 G, nose stays -5..-9°. The
  stick went forward (to -0.17) about a second **before** that raise.
- Pedal goes into the turn, 0.3-0.8, held through it. Aft stick is +0.1..+0.4 over trim.
- Petrovich's two upset breaks did the opposite: a second raise to 0.96-1.0 while still banked.
- 300 R is the user's G rule shown by the user's own flight: aft stick +0.28 with collective 0.55 at
  284 km/h -> nose rate 18 °/s, 2.0 G, speed 284 -> 258 in about 3 s.
- Height lost is 160-270 m. The explore answer was 100-150 acceptable, *"200 is getting to be quite a
  lot"*. These were flown with height to spare; whether they are the reference for height lost is a
  question for the user.

## What this changes for the plan

1. The collective-to-stick correction: 2x at 250-300, 3x at 200, more below, and not zero at 100.
2. Lowering needs its own term; a mirror of the raise has the wrong sign at 150+ from level flight.
3. The stick should lead the lever, not follow it (one speed's evidence: 250).
4. Aft and forward stick are not symmetric. Nose-up must be caught within about 2-3 s at 250+; the
   bound belongs on nose-up rate (shape E), more than on G.
5. A break at 200+ holds or lowers the collective while banked, and raises it as the bank comes off.
   Shapes A and B agree with this.
6. Rolling adds pitch and aft stick adds roll, but these are small next to the collective terms. The
   pedal-to-roll reversal means a fixed-sign term there would be wrong.

Answered by the user the same day: `explore-notes.md`, "After the reference flights" (one third of AGL
height at entry; slow breaks accelerate to 200+; axis effects the same in banks and climbs; no more
hand-flown data needed).
