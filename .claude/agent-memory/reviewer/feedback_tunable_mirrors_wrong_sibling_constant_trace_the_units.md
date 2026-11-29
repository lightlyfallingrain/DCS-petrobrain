---
name: feedback_tunable_mirrors_wrong_sibling_constant_trace_the_units
description: A tunable's own #: comment justifies its value by "mirroring" a sibling Lua constant -- check the sibling is actually the right boundary (not just a nearby one) and that the body-layer field compared against carries the same physical quantity (IAS vs. ground speed), not just the same unit (km/h).
metadata:
  type: feedback
---

BL-16 lift-vector-law debug pass, 2026-11-29. `decide_pedal_binding_speech`'s new
`PEDAL_BINDING_SPEECH_MAX_KMH` (80.0) justified itself by "mirrors `flight_profile.lua`'s own
`lambda_forward_kmh` (80.0) -- the existing boundary... for 'the hover/low-speed regime'." When the
user tightened the threshold to 25 km/h (the actual hover boundary, matching `BL-B144`'s own spec
"Hover state is ground speed < 25 km/h" and `flight_profile.lua`'s own `lambda_hover_kmh`, 25.0,
same profile), the citation turned out wrong on a second axis too: the field it gates on
(`FlightControlState.measured_speed` / wire key `fc_measured_speed`) is **indicated airspeed**
(`measured_speed = measured_ias_mps * 3.6` in `flight_control.lua`), not ground speed -- while both
`lambda_hover_kmh` and the hover spec it was meant to mirror are explicitly ground-speed quantities
("the full vector length, sideways component included"). At an 80 km/h threshold the IAS/ground-
speed divergence from wind was unlikely to matter; at 25 km/h, right at the hover boundary, it is a
real correctness gap (a genuine hover with headwind reads a higher IAS than ground speed, so the
gate could wrongly stay silent). The data to fix it was already on the wire and simply unread:
`aircraft-layer`'s schema already serves `fc_est_v_g` (ground speed magnitude, m/s, the same
quantity `lambda` itself uses) via `GET /flight_control/latest`; body-layer's own
`FlightControlState` never parsed it.

**Why:** "mirrors constant X" in a comment is a citation, not a proof -- it names where a number
came from, not that X is the *right* boundary for this new use, and does not say whether the two
sides of the comparison carry the same physical quantity. A unit match (both km/h) reads as
sufficient on a skim; it is not.

**How to apply:** whenever a new tunable's own comment says it reuses/mirrors a sibling constant
from another module (especially cross-language, Lua profile -> Python tuning), (1) check there
isn't a *closer* sibling constant that names the exact boundary more precisely (here,
`lambda_hover_kmh` sat right next to the one actually cited, `lambda_forward_kmh`, and was the
better match); (2) trace the field it's compared against back to where it's actually computed
(`grep` the assignment in the Lua source, not the docstring) and confirm it's the same physical
quantity the cited sibling constant uses -- IAS vs. ground speed, ASL vs. AGL, and similar pairs are
the recurring trap in this codebase. [[feedback_verify_the_mechanism_a_comment_claims_not_just_the_behaviour]]
