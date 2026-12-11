---
name: check-edit-scope-against-named-lines
description: when a plan decision names exact line numbers/functions for an edit, diff every line the implementer actually touched against that name -- not just whether the net behaviour is right
metadata:
  type: feedback
---

BL-B154 amendment 15 (plan 1.26 D15-1) named exactly two lines (`flight_control.lua:5893`,
`:5894`, the `measured.pedal_ceiling_positive/_negative` seam) for a fix, "the same expression
`pedal_ceiling_gate` already uses." The implementer's actual diff also changed
`pedal_ceiling_gate` and `learn_pedal_ceiling` themselves to read `flight_profile.ACTIVE...`
directly instead of their own `profile` parameter -- almost certainly an unintended
search/replace spillover, since both functions still read other fields off `profile` normally.
It was harmless (the sole call site always passes `ACTIVE` in) and every test passed, so reading
only test results or the plan-vs-built summary would miss it entirely.

**Why:** a plan that names exact lines for a change is implicitly scoping the edit; a diff that
touches more than those lines under the same decision is either (a) a disclosed, reasoned
departure (this project's implementers list these, and most are fine) or (b) accidental scope
creep that happens to be harmless now and a landmine later (a future test passing a scratch
`profile` to one of these functions would get silently wrong behaviour). Neither test runs nor
the implementer's own "Built differently" list can be trusted to surface (b) -- it has to be
caught by diffing the named lines against the actual touched lines.

**How to apply:** whenever a plan decision names specific file:line locations for a mechanical
change (a seam fix, a seed, a single expression swap), check the diff hunk by hunk against that
name. A function whose *signature* still takes a parameter it no longer reads from is the
tell -- it is never itself a sign of correct behaviour, only of an edit that outran its own scope.
