---
name: released-demand-is-not-a-held-actuator
description: Setting a loop's demand to zero ("released") is not leaving the actuator alone -- an integrator on (0 - measured) still regulates; BL-16's break wobble rode on exactly this (2026-11-30)
metadata:
  type: feedback
---

BL-16 LV-2 rework "released" a break's vertical channel by blending `a_u_d` to 0 and wrote that
this meant "no climb/descent is demanded at all". The collective law kept running
`c_dot = k_collective * (a_u_d - a_u)`, so release meant *hold vertical acceleration at zero*: a
regulator on the measured sink's rate of change. At 224 km/h that regulator closed a loop through
the aircraft's collective -> pitch coupling (pitch ~1.4 s behind collective, 1 deg ~ 1 m/s of
vertical speed) and rang pitch +-13 deg (sortie 6). The pilot's technique is set-and-hold: lower
the collective at roll-in, leave it, restore on roll-out (sortie 9). Same review also found
`break_collective_drop_frac` 0.25 labelled "20-30 % of lever travel" while applied in -1..+1
command units (12.5 %).

**Why:** a plan's prose described the intent of the demand, not what the integrator does with it;
three review passes and a debug pass (BL-B146 blamed an anti-windup gate) read the prose.

**How to apply:** whenever a plan "releases", "frees" or "lets go of" a channel by zeroing its
setpoint, write the actuator equation with that setpoint substituted and ask what it now
regulates. If the pilot would hold the control, the design is a held value plus explicit
protective overrides, not a zero setpoint. And for any "% of travel" constant, check the domain
span (here 2.0) at the site where it is applied. Related: [[flight-control-rate-vs-value-bias]],
[[break-turn-is-unload-not-pull]], [[read-the-flight-trace-before-designing-from-its-label]].
