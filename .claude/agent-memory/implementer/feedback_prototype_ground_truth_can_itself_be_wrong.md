---
name: feedback_prototype_ground_truth_can_itself_be_wrong
description: A hand-written prototype script handed over as "ground truth" for comparison can itself have the exact bug being ported away from -- check its own output against the real picture before trusting a diff against it
metadata:
  type: feedback
---

On raster-chart-viewer's U20 correction 5 (chart graticule corner reading), the evidence directory
handed over a prototype's own output (`corner_pick.json`, from `pick.py groups()`) as the reference
to match within 4px. Two of its own singleton-vertex entries at an undetected jog (32N/33N 39E)
turned out, on a close-up render against the real chart picture, to be wrong themselves -- the
prototype's own `groups()` is border-label-only with no evidence-based split, the same limitation
this task's own Cause 1b was fixing in the ported code. Comparing a new implementation's output
against this file at those two vertices made a *correct* reading look like a ~900m regression.

**Why:** "ground truth" supplied for acceptance is itself code, written under the same constraints
and by the same process, and can share the bug the new work is fixing. Trusting a diff against it
without checking the diff's own direction against the real artifact launders the error into a
false "regression."

**How to apply:** when a comparison file is **not** the actual picture/sensor data (it's a program's
output), and a diff shows a disagreement, render the disputed case against the *real* source data
before concluding either side is wrong -- especially at a comparison file's own known-weak spots
(here: non-seam vertices with an undetected/mislabelled border, i.e. exactly where the new fix adds
capability the reference script never had). See [[feedback_corner_prior_cannot_resolve_isolated_ambiguity]].
