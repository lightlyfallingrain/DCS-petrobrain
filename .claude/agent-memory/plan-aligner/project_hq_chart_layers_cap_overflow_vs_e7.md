---
name: hq-chart-layers-cap-overflow-vs-e7
description: HQ chart layers plan traced E1-E10 cleanly, including a round-3 user override of E6; one gap found in an unspecified resource-cap transition against E7's "never silently lost"
metadata:
  type: project
---

RC-4 / plans/hq-chart-layers/plan.md traced cleanly against alignment.md's E1-E10: every open
assumption the goal check named was settled the way that serves the why, including a direct user
override of E6 (round 3: "no replace. New sheet, new drawings. User can delete the old one") which
the plan carried consistently through both mermaid diagrams, the Stage 4 test list and the
co-moving-fields table (U2 "to bottom" likewise applied everywhere, with the pre-correction "on
top" recommendation left intact only inside its own superseded "Decisions Requiring User Input"
box — that is not drift, it is the history of the decision).

**The one gap found a different shape than the usual "stage builds the easy proxy instead":** a
*resource bound* (`Published (not binned) per terrain | at most 50`) stated in the Bounds table
with no stated overflow transition anywhere else — not in the sheet-lifecycle `stateDiagram-v2`,
not in the Stage 3 route table, not in the test list. Both ways of filling that silence break
something the plan otherwise holds: silently evicting the oldest published sheet breaks E7
("never silently lost"); silently rejecting a new send breaks E8's own shape (a failure that does
not surface to the caller) one step earlier than where E8 was checked.

**How to apply:** when a plan's own Bounds/limits table states a cap with no stated behaviour at
the cap, check it against whichever expectation promises persistence or "nothing lost" — a cap
with unspecified overflow is exactly where an quiet auto-evict would land, and the plan's silence
on it is itself the finding, not evidence the question doesn't arise. General enough it may belong
in `docs/BEHAVIOUR_ALIGNMENT.md`'s calibration cases too: an unstated resource-cap transition
colliding with a "never silently lost" expectation is a recognisable shape, not one-off.

See [[project_bl16_m3_answered_decision_not_backfilled_into_risks_card_tests]] for the related
shape (an answered decision not backfilled everywhere) — this case differs: nothing was answered
and then missed; the transition was simply never specified.
