---
name: noisy-reference-sizes-levels-not-gains
description: A wobbly hand-flown reference (SAU off) is still a guideline for input LEVELS and directions (trim, pedal per turn rate, bank per drift) and a test expectation -- only loop gains/damping are unsizable from it (user, 2026-11-30)
metadata:
  type: feedback
---

When a reference flight is noisy (BL-16 sortie 10's hover, SAU off), do not drop it as "low
confidence, not a sizing source". Smooth it (4 s means) and use it for what inputs are needed --
trim levels, how far a control moves for a given manoeuvre, which control does the work -- as
guidelines and test/card expectations. Only gains and damping are unsizable from it.

**Why:** the user, verbatim, after the investigator and the architect both set the sortie-10 hover
aside: *"they do present a guideline of what is needed, even if it should be smoother (as it is with
SAU) when Petrovich flies."* The smoothed reading then checked the existing hover law cleanly
(turn pedal per deg/s, drift-hold bank per m/s) and exposed a real gap (the new speed-pedal term
points the wrong way leaving the hover).

**How to apply:** for any pilot reference, split "what level/direction" (usable even when noisy)
from "how fast to correct" (needs a clean, SAU-on or law-held baseline). Put the first into a
comparison table against the law's constants and into the tests; say plainly that the second is
not sized. Related: [[released-demand-is-not-a-held-actuator]].
