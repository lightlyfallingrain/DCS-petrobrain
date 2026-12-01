---
name: ceiling-gate-margin-test-needs-a-believable-seed
description: a toy-plant test for a "near the believed ceiling?" margin gate (flight_control.lua's live-corrected pedal ceiling, BL-16 low-speed yaw authority amendment) silently never fires if the plant's real physical stop is far from the test profile's own seed -- the margin test compares against the SEED, not the real stop, so a "wrong seed" scenario must still seed close enough to the real stop for the margin band to reach it
metadata:
  type: feedback
---

Built `TestPedalCeilingLearner` (`aircraft-layer/tests/test_flight_control_lua.py`, BL-16 low-speed
yaw authority amendment, section A) against a toy pedal plant with a real physical stop at 0.5,
using this harness's default seed (1.0, full axis range). The gate
(`pedal_ceiling_gate`/`fc_pedal_ceiling.*`) never fired at all: `abs(p_meas) >= believed_ceiling -
margin` compares against whatever the CURRENT belief is (the seed, until corrected), and being
pinned at 0.5 is nowhere near a 0.05-wide margin band around a believed ceiling of 1.0 — the test's
own status field (`fc_pedal_ceiling_negative`) came back `null`, meaning the learner never ran a
single step.

This is not a bug in the mechanism — a believable first-cut seed (the real `0.678` the production
profile ships, from an actual probe reading) is close enough to any real stop that the margin test
reaches it well before the integrator's own clamp does. The trap is specific to *testing* a "wrong
seed, then corrected" scenario: the seed has to be deliberately wrong but still close enough to the
plant's real stop for the margin gate to register "near the ceiling" at all, or the scenario never
exercises the learner.

**How to apply:** when testing any "near the believed X" margin gate with a deliberately-wrong
seed, pick the wrong seed within one margin-width of the real value you want the learner to
converge to, never an arbitrarily-far value (even though "arbitrarily wrong" sounds like the
stronger test). Confirm the gate actually fired by checking its own output field is non-null
before trusting a convergence assertion against it.
