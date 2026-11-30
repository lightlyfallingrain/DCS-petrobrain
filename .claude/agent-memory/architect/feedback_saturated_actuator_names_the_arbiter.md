---
name: saturated-actuator-names-the-arbiter
description: When two goals share one saturated actuator, find which OTHER channel actually divides the resource before designing the trade-off -- BL-16 mode 1, climb vs acceleration at full collective is decided by pitch, not by the vertical governor (2026-11-30)
metadata:
  type: feedback
---

When a plan has to "balance" two goals that compete for one actuator, first write down what each
channel can still move once that actuator is at its stop. The arbitration has to act there.

BL-16 sortie 12: "no acceleration while climbing". The diagnosis proposed changing the vertical
governor's lead (to 0) plus a fixed share on the acceleration cap. Reading the block showed:

- the governor's lead only keeps the collective on its stop; what froze the speed was a separate
  `v_ref` yield and `theta_speed_give`, both keyed on any shortfall. A named mechanism in an
  earlier plan ("it maps onto one number, the governor's lead") was wrong about its own code;
- with the collective saturated the vertical loop has nothing left, and forward acceleration comes
  from tilt whether or not there is power. So pitch alone divides the power, and an unarbitrated
  speed channel takes everything and can push the climb below zero.

The design that follows: scale the speed channel's acceleration cap by the fraction of the wanted
climb rate actually achieved (equal shares, one bias constant, a minimum share). Measure "wanted"
from the goal error, not from the governed reference, which by then tracks the measured value.

**Why:** a fixed open-loop share cannot stop the starved goal going negative, and a change to the
saturated channel's own reference changes nothing while it is saturated.

**How to apply:** for any "X and Y share Z" request, list per channel: saturated or free; what the
free one costs the other per unit. Put the trade-off on the free channel, drive it from the
starved goal's achieved fraction, and state its static loop gain in the plan with the knob that
softens it. Related: [[released-demand-is-not-a-held-actuator]],
[[read-the-flight-trace-before-designing-from-its-label]].
