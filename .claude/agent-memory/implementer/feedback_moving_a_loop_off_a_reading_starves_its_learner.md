---
name: moving-a-loop-off-a-reading-starves-its-learner
description: BL-B154 amendment 10 (one flight law, DCS video game add-on) -- when a plan moves a control loop off a reading (pedals off the ball onto the sideslip), every learner gated on that reading being nulled (the sideslip-at-rest trim, "learn while the ball is centred") goes inert; and a closed-loop bench can pass with the new term removed, so pin it with a one-step test that reaches the command
metadata:
  type: feedback
---

Met building plan 1.20 (2026-12-07), invisible from the plan text, which said "the ball keeps one job: it
teaches the sideslip at rest":

1. **A learner whose gate assumed the old loop nulled its signal has nothing to learn once the loop moves.**
   D5-3/D8-2's trim learns the sideslip *while the ball is centred* -- true only while the pedals drove the ball
   to centre. With D10-5's integral holding the sideslip at the law's own rest, a wrong rest leaves the ball off
   centre (gate shut forever) and a right one is already the target (zero update). Existing tests (aq) showed it
   at once: a 4.3 deg wrong trim stayed wrong. Reported as a design gap, not patched.
2. **A closed-loop toy can pass with the new term deleted.** Removing D10-5's pedal movement (ball term also off)
   passed every (bl) cycle and turn case, because D10-4 alone held the toy's nose. Only a one-step test pinned
   D10-5, and only once it asserted the movement *reaches the command* (difference in `cmd.d` with the gain
   doubled), not just a debug field the law computes -- a mutation that computes the field and drops it from
   `dd` passed the field-only version.

**Why:** both are negative-space shapes: "the trim still learns" and "the term does something" were green by
default until a counterfactual (old-law recording, mutated scratch copies of the law) said otherwise.
**How to apply:** when a plan changes what a loop closes on, grep every gate and learner that reads the old
signal and ask what nulls it now; for every new term, run a mutated copy without it against the whole new test
set before trusting the closed-loop cases. Related: [[feedback-bench-diff-by-recording-lua-driver-outputs]],
[[one-law-ground-stage-traps]], [[counterfactual-restore-method]].
