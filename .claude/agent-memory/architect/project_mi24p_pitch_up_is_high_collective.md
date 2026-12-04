---
name: mi24p-pitch-up-is-high-collective
description: BL-B154 Stage 0 flight (2026-12-04) - the Mi-24P pitch-up in DCS follows collective at 0.85+ under load from 200 km/h up, not speed alone; at low collective the airframe is stable in angle of attack. Plus the trace-reading traps met in that analysis.
type: project
---

Measured on the BL-B154 Stage 0 debug flight (`plans/flight-law-one-law/stage0-analysis.md`): three pitch-ups, at
200, 258 and 275 km/h, all with the collective at 0.88 to 1.00 and 1.2 to 1.6 g; 0.6 /s of forward stick did not
stop any of them, and the stick used per degree of angle of attack (0.039 to 0.044) matches sortie 15's 0.036.
Stick-held lowerings to low collective at 150 to 250 km/h were stable (−0.3 to −1.1 °/s² per degree).

**Why:** the one-law plan framed the instability as "at 250 and above" and proposed one `M_air` number for the
airframe's nose moment. One number cannot be both signs; the collective position decides which.

**How to apply:** when a plan or diagnosis attributes a Mi-24P nose-up to speed, check the collective and load at
that moment first. Reading these traces: `dbg_off` appears one row (0.038 s) before `out_*` changes; the law step
is 26.3 per second, not 30; a regression of acceleration on control position without a damping term always finds
lag 0, so a "lag scan" result depends on the model; and high-load samples from upsets bias the stick's apparent
effect low, so they cannot stand in for clean steps in a steady turn.
