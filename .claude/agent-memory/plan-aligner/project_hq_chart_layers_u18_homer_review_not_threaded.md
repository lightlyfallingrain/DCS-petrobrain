---
name: project_hq_chart_layers_u18_homer_review_not_threaded
description: hq-chart-layers Stage 2 revision (U10/U11 hybrid click calibration) — U18's accepted recommendation had a conditional first clause that never reached the implementation stage
metadata:
  type: project
---

hq-chart-layers' "continue with map alignment" blanket acceptance took U12-U18 "at their
recommendations." U18's recommendation text was two-part: "review the NDB homers first; if still
short, yes" (accept a 10-navaid, 4-sheet gate floor instead of U6's 12/4). `fit_chart.py
navaid-gate`'s Stage 2.5 task list in the amendment only names clicking candidates and comparing
residuals against the U6/U7 bar — nothing carries out the review of the AIRPORT_HOMER/NDB crops
that `stage2-gate-run4-progress.md` had already flagged as "not yet reviewed." A conditional
recommendation's gating clause is as easy to drop as a plain decision's scope, and a blanket
"take the recommendations" acceptance does not itself check that every clause of each
recommendation landed somewhere.

**Why:** caught by re-reading U18's own sentence against the Stage 2.5 implementation-plan bullet
list and against the earlier gate-run report that named the unreviewed crops by file
(`homers_{a,b,c}.png`). The same evidence (the plan's own prior gate-run note) that justified the
fallback in the first place is what shows the fallback's precondition was skipped.

**How to apply:** when a `U<n>` recommendation reads as a sequence ("do A first; if still short,
B"), check the stage it is cited against for a step that does A, not just one that does B. A
blanket "continue with the recommendations" acceptance covers the recommendation's number, not
automatically its procedure.

See also [[project_bl16_m3_answered_decision_not_backfilled_into_risks_card_tests]] — same shape
(an accepted decision's text not threaded into the stage that acts on it), different plan.
