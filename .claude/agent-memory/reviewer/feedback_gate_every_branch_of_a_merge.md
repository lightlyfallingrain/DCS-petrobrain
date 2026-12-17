---
name: feedback_gate_every_branch_of_a_merge
description: A trust gate added at a merge's "complete" branch must also cover its "partial/still missing" sibling branch -- BL-B166's faint-reply fix missed it once
metadata:
  type: feedback
---

When a review asks for a gate on data entering held state (a confidence floor, a validity check),
check every branch that writes that state, not only the one the finding named. BL-B166 round 1
asked that a faint (< `CONFIRM_FLOOR`) voice reply completing a held command not be acted on; the
fix gated the "complete -> classify -> act" branch, and the sibling "still missing -> store the
partial fill and re-ask" branch kept storing the faint values. Found only by reading the fix diff
in round 2.

**Why:** the finding is phrased by its symptom (an action), the defect is the untrusted input; a
fix placed at the symptom leaves every other consumer of the same input open.

**How to apply:** for a gate fix, list the writes of the guarded state (`grep` the field), and
confirm the gate sits before all of them -- usually at the top of the function, not at one branch.
