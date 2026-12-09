---
name: feedback_deferred_plan_item_shipped_without_unmarking
description: plans/rc3-chart-measuring/plan.md's "Out of scope" section still read "whether the ruler's ticks get labels back... deferred to RC-B3" after the exact same thing (km numbers at major ticks) was built in the same batch (452917fe) on direct user instruction -- every other reversed Out-of-scope/Chosen-first-cuts line in the same plan got a ~~superseded~~ marker, this one didn't. Check every "Out of scope" / "deferred to backlog item X" line in a plan against what the batch under review actually built, not just the plan's own numbered U<n>/C<n> decisions.
metadata:
  type: feedback
---

Found at RC-3 review 4 (`plans/rc3-chart-measuring/review-4.md`). The plan's "Out of scope"
section had: *"Look and feel, including whether the ruler's ticks get labels back ([[RC-B3]];
flagged by the user as needing visual testing first)."* The same batch under review built exactly
that — km numbers at major ticks, `452917fe`, direct user instruction "draw numbers at major
ticks" — but the "Out of scope" line was never touched. Every *other* reversed decision in this
same plan (U21's 200 km ruler → U26's 10 km default; C5's 150 px width → U26; C6's screen-px
floor → removed) got the project's own `~~superseded~~`-prefix convention when it changed; this
one, phrased as a deferral rather than a numbered decision, was missed.

**Why this is a distinct check from the accepted-items-ledger pass:** the ledger
(`.claude/scripts/accepted-items-ledger.sh`) and reviewer.md's own "every accepted plan decision
is present" check both look *forward* — did something promised get built or explicitly deferred.
This is the mirror case: something the plan says **is** deferred, and the deferral text itself
goes stale the moment a later direct-feedback commit builds it anyway, with nothing editing the
plan to say so. A plan's own backlog cross-reference (`[[RC-B3]]`) can end up claiming scope that
was already partly shipped, which risks the backlog item re-planning work that's done.

**How to apply:** when checking a batch of commits against a plan, don't only hand-walk the
numbered `U<n>`/`C<n>` decisions (as `reviewer.md`'s own ledger-miss guidance already says to do
when headings are non-canonical) — also re-read the "Out of scope" section's prose for any line
whose *subject* matches something the diff under review actually touched, regardless of whether
that line has an id. If the batch built it, the "Out of scope" line needs the same
`~~superseded~~` treatment every other reversed decision in the plan already gets, and the backlog
item it points to needs a one-line note so it doesn't re-plan shipped work (done here on
`raster-chart-viewer/ROADMAP/RC-B3.md`).
