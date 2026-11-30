---
name: deadband-on-a-trigger-is-not-a-deadband-on-the-loop
description: "Ignore changes under N %" needs every path that reads the signal to ignore it -- gating BL-16's terrain look-ahead would have left the AGL height hold following every bump; and "ignore, then restore fully" needs a latch plus a bumpless frame switch (2026-11-30)
metadata:
  type: feedback
---

Before planning a deadband, list every loop that reads the signal the user wants ignored. A
deadband on one trigger leaves the others reacting.

BL-16, terrain following: the user asked that terrain changing the AGL by <= 10 % be ignored. The
plan text recorded this as "a deadband on the routine terrain branch" (the look-ahead trigger).
The height hold itself is in the AGL frame and feeds back on radar AGL, so an 8 m bump is an 8 m
height error whatever the look-ahead does. Three more things fell out of reading the code:

- "ignore inside the band, restore fully outside it" is hysteresis. A dead-zone function restores
  only to the band edge. It needs a mode bit (HOLD / FOLLOW) and a release threshold well inside
  the entry threshold. The existing in-band test (10 % of goal) equalled the deadband, so reusing
  it would have entered and left on one number.
- HOLD means a different measurement frame (height above a frozen ground datum). Switching frames
  must shift the reference by the accepted drift in the same step, or the feedback steps.
- A higher-rank path can make the deadband invisible: at goals <= 50 m the protective look-ahead
  uses the goal as its clearance and fires on any relief. That became a user decision.

Also from this pass: a routine limit and a protective trigger that use different caps (U31's 2.0
vs the floor trigger's 1.0) meet near the boundary. Check the routine plan against the protective
trigger's own inequality (here: goals within 16 m of the floor always tripped it) and bound the
routine reference so it cannot trip protection alone.

**Why:** the short version would have been built, flown, and reported as "still follows every
bump"; the user had already said they would wait for sortie results before building it.

**How to apply:** for "ignore X below a threshold": grep every reader of the signal; decide whether
restore is to the edge or to the centre; if the centre, plan the latch, the release band and the
frame shift; then check which higher-rank mechanism fires first in the regime the user cares about.
Keep one constant that turns the new mode off and leaves the old path bit-identical. Related:
[[check-setpoint-frame-before-blaming-the-loop]], [[saturated-actuator-names-the-arbiter]].
