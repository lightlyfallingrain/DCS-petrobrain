---
name: mi24p-pitch-up-is-high-collective
description: BL-B154 Stage 0 flight (2026-12-04) - the Mi-24P pitch-up in DCS follows collective at 0.85+ under load from 200 km/h up, not speed alone; at low collective the airframe is stable in angle of attack. Plus the trace-reading traps met in that analysis.
type: project
---

Measured on the BL-B154 Stage 0 debug flight (`plans/flight-law-one-law/stage0-analysis.md`): three pitch-ups, at
200, 258 and 275 km/h, all with the collective at 0.88 to 1.00 and 1.2 to 1.6 g; 0.6 /s of forward stick did not
stop any of them, and the stick used per degree of angle of attack (0.039 to 0.044) matches sortie 15's 0.036.
Stick-held lowerings to low collective at 150 to 250 km/h were stable (−0.3 to −1.1 °/s² per degree).

Flight 2 the same day (`stage0-analysis.md`, F1 to F5) added: a forward stick going in with the raise (0.33 per
1.0, needed 0.34 to 0.40) holds the nose at 275 km/h and 0.88 collective, where the held stick diverged; a raise
while sinking 5.5 m/s (angle of attack +1.5°) puts the nose down, as a kick during the movement only, with no
airframe moment after it; the stick is 28 to 50 % stronger at 1.4 g than at 1 g on written steps; the collective's
lift effect in a banked turn is the level value times the cosine of the bank; the level angle of attack sat 2°
higher than in the reference flights at every speed (it moves with load-out); from 78 % engine RPM a raise costs
2.4 to 3 times the rotor RPM it costs from 88 %, and the engines spool at 6.3 %/s whatever the raise's pace.
Today's law overshoots its bank by 10.5° in a turn roll-in at 31 °/s; a steady 45° turn for measuring needs
`heading_accel_cap_deg_s2` 2 and `t_roll` 6.

**Why:** the one-law plan framed the instability as "at 250 and above" and proposed one `M_air` number for the
airframe's nose moment. One number cannot be both signs; the collective position decides which.

**How to apply:** when a plan or diagnosis attributes a Mi-24P nose-up to speed, check the collective and load at
that moment first. Reading these traces: `dbg_off` appears one row (0.038 s) before `out_*` changes; the law step
is 26.3 per second, not 30; a regression of acceleration on control position without a damping term always finds
lag 0, so a "lag scan" result depends on the model; and high-load samples from upsets bias the stick's apparent
effect low, so they cannot stand in for clean steps in a steady turn.
