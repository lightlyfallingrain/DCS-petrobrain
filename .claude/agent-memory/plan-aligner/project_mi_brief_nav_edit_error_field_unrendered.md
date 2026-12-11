---
name: mi_brief_nav_edit_error_field_unrendered
description: mi-brief-nav-edit plan check — server-side per-row error field existed but the static-page UI spec never rendered it, so a "visibly refused" expectation would have shipped as an indistinguishable blank dash.
metadata:
  type: project
---

Plan check on `feature/mi-brief-nav-edit` (2026-12-10) traced cleanly otherwise (E1-E5, E7 met;
E8-E11 correctly deferred to Stage 2's own outline, each named there with the expectation
restated). One gap: E6 required a bad/out-of-theatre MGRS to be "visibly refused" on its row. The
plan's `recompute_nav_table` correctly attaches `error: str` per failed row and blanks its
touching legs to "—" — but the "Static page" implementation bullet list (debounce, `edited`
marker, re-render of course/distance/MGRS) never mentions rendering `error` itself. A blank dash
looks identical to "not computed yet" and a genuine refusal — the data existed server-side, the
render spec just never used it.

**Why this is the shape to watch for:** the error/refusal *logic* was built correctly (the hard
part), but the plan's own enumerated UI bullet list is exhaustive-looking and easy to trust as
complete — the gap is an omission from a list, not a wrong design, so it reads as "surely covered"
unless each bullet is checked against the expectation it's supposed to deliver, not just skimmed
for plausibility.

**How to apply:** when a stage's own "what the page renders" bullet list is itself the evidence
for an E<n>, check that list names the specific field/value the expectation needs shown — not just
that the feature area (e.g. "re-render course/distance/MGRS") is present. A server-side field with
no rendering instruction anywhere in the plan is a likely silent drop.

See [[project_bl_b124_hybrid_channel_unaddressed]] for the general pattern (a plan addresses the
common channel/case cleanly but the completeness claim needs grepping the actual list against
every expectation, not trusting the list's own framing).
