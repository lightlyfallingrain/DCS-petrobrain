---
name: plan-criteria-vs-plan-bench-numbers
description: BL-B154 amendment 4 (DCS video game add-on flight law) -- a plan's own bench table can already break the test criterion it writes beside it; and a "the reference is not carried" counterfactual must be the old copy-the-rate code, not a frozen clock, which also leaves the reference still
metadata:
  type: feedback
---

Two traps met building plan 1.14 (`plans/flight-law-one-law/`), 2026-12-05:

1. **Read the plan's own bench table against the criteria it writes for the tests before coding the tests.**
   Test (aa) asked "the wanted bank never steps more than 3 deg"; the plan's own table beside it read 3.8 deg
   at 150 km/h, and its "D4-1 alone" column (the sideslip-missing case) 2.0 to 5.0 deg. Three of five failing
   bench cases were this: the code reproduced the plan's figures exactly. Finding it early lets the report say
   "the plan's numbers, not the build" in one line instead of looking like a defect.
2. **A counterfactual for "X is not moved" must reproduce the old mechanism that moved it.** A mutant that
   makes `wait_factor` two-sided freezes the clock, so the reference also stays still and the test passes
   green: no evidence. The real red was running the test drivers against the base law (`git show <base>:...`
   into scratch, loaded through the test's own driver with `law=dofile(...)`).

**Why:** both are negative-space or criterion-shaped checks where green is the default answer.
**How to apply:** for any bench gate the plan states, find the plan's own number for that case first; for any
"does not move / is not carried" test, run it on the pre-change code, not on a mutant of the new code.
Related: [[one-law-toy-and-incremental-law-traps]], [[feedback_scratch_variant_of_the_law_not_the_working_file]].
