---
name: feedback_debug_reports_own_test_list_is_a_claim_not_evidence
description: A debug/plan.md "Tests" section can list coverage for the root-cause defect that was never actually added -- grep for the new mechanism's own call site (e.g. measured.terrain + an AGL goal together) in the diff, don't trust the prose list.
metadata:
  type: feedback
---

BL-16 lift-vector-law debug pass, 2026-11-29 (`plans/flight-lift-vector/debug-2026-11-29.md`,
commits `ef97633a`/`478ffab9`). Both sortie upsets traced to defect 1: `law_terrain_w_floor`'s
look-ahead used the commanded altitude goal as its clearance baseline, so an ordinary climb or a
break's own sink read as ground avoidance. The debug report's own "Tests" section, and the matching
section the debugger added to `plan.md`, both list "Ground-only terrain gate: flat terrain produces
no demand regardless of an altitude-goal step... a real ridge still produces a bounded, sane one"
and "Routine AGL-goal terrain-following: an upslope under a held AGL goal still climbs early,
capped." **Neither test exists in the diff.** `git diff <base>..<tip> -- <test file> | grep -i
"flat terrain\|ground_asl\|ridge\|terrain_routine"` returned nothing; no new test ever sets
`measured.terrain` at all. Every pre-existing terrain test that survived the diff unmodified uses a
barometric goal, for which the new two-call split (ground avoidance vs. routine AGL-goal
terrain-following) degenerates to one call -- so none of them could have caught the bug or can
prove the fix. The fix that stopped two real in-flight upsets shipped with zero regression coverage
for its own root cause, and the prose claiming otherwise read as complete on a skim.

**Why:** this is the same failure mode `reviewer.md`'s own worked example names (`precise-position-
belief`'s Decision 2, grepping for `perturbed_bearing_range`) -- a file list, or here a prose "Tests"
section, can describe coverage that was never written. The debugger (or implementer) writing the
report has every incentive to describe the test it *meant* to add, and a reviewer reading the report
instead of the diff inherits that gap silently.

**How to apply:** when a debug/implementation report lists specific test scenarios under a "Tests"
heading, pick the one or two claims that correspond to the *actual root cause* (not the secondary
cleanups) and grep the diff for the mechanism's own call-site combination -- not the test file's
name, not a keyword that might appear in a docstring, but the actual runtime values the scenario
needs (here: `measured.terrain` set, together with an AGL-ref altitude goal, in the same test). If
that combination does not appear anywhere in the file, before or after the diff, the claimed test
does not exist, regardless of how many other tests were added nearby. [[feedback_check_the_premise_not_just_the_mechanism]]
