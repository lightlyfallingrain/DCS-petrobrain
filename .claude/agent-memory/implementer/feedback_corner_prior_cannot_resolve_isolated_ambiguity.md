---
name: feedback_corner_prior_cannot_resolve_isolated_ambiguity
description: A better search-seed/prior for an ambiguous two-close-real-lines corner only moves which side reads wrong, never removes the ambiguity -- don't chase a third prior, surface the disagreement instead
metadata:
  type: feedback
---

On raster-chart-viewer's chart-corner reader (`chartlines._read_corner`/`paper_sheets._vote`),
when a vertex has no sheet-mate to cross-check against and the real chart ink has two close,
equally-dark candidate lines (e.g. a genuine jog or a nearby road/grid line), **changing the
search/vote prior does not fix the ambiguity -- it only changes which of the two real candidates
wins.**

Tried twice on the real Syria 32m chart (U20 correction 5, `plans/hq-chart-layers/plan.md`'s dated
note): a whole-edge chord-intersection prior fixed 4 flagged vertices but broke the *other* side of
the same jog at 32N/33N 39E; a purely local (`near_crossing_point`) prior flipped which side broke,
at the same vertices. Reverting to the original raw base-model (TM projection) prior and checking
by eye against the real chart picture showed **both** sides were actually correct all along -- the
apparent "regression" was an artifact of comparing against an unreliable ground truth
([[feedback_prototype_ground_truth_can_itself_be_wrong]]), not a defect in either prior.

**Why:** a prior only breaks a *tie* between near-equal candidates; it cannot make an inherently
ambiguous vertex (no cross-check available) stop being ambiguous. Three "better prior" attempts
across this project's own corner-reading work (chord, local extrapolation, and whatever a next one
would be) all hit the identical shape of result.

**How to apply:** if a held-out/ground-truth check flags a regression at an isolated,
sheet-mate-less corner after a prior or seed change, render a close-up of the real picture at that
exact vertex before assuming the new code is wrong -- check whether the comparison baseline itself
might be the one that is wrong. If the ambiguity is real (two real lines genuinely close together),
the right fix is to surface it (a `measured_gap_m`-style quality report) rather than chase a fourth
prior that will just flip the coin again. See also
[[feedback_vote_must_exclude_disagreeing_members_not_force_consensus]].
