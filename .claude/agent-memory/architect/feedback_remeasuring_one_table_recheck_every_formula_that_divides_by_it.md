---
name: remeasuring-one-table-recheck-every-formula-that-divides-by-it
description: When a flight re-measures one constant or table, recompute every formula that uses it across its whole range before writing the new value into the plan - BL-B154 amendment 3 nearly shipped a state factor dividing by 0.7 deg, and re-fitted one case while worsening another.
type: feedback
---

When a measurement replaces a constant or a table in a plan, recompute every formula that reads it, at every
row of the table, and against every other case the old value had been checked on, before writing the new value.

**Why:** in BL-B154's amendment 3 (2026-12-04) the Stage 0 flights moved the level angle of attack table up by
2° and suggested moving `alpha_0` from +2° to 0°. Each change was right for the case that prompted it (a raise at
275 km/h, a raise while sinking at 250 km/h). Together they made the plan's `f = (alpha_0 − alpha_h) / (alpha_0 −
alpha_level(V))` divide by 0.7° at 150 km/h, so 1° of angle of attack would have swung the factor over its whole
range, and they pushed the factor to its upper bound in every climb, which made the three lowerings out of a
climb that the old values fitted within 20 % come out 1.8 times too large. Caught only because the climb case was
recomputed by hand after the edit was already written. The fix was a form with a fixed span and a lower top
bound, not a third number. Same pass, smaller: a window was restated as "12 steps = 0.46 s" from the plan's own
text when the profile declares it in seconds (`rpm_rate_window_s` 0.4).

**How to apply:** for each constant an amendment changes, grep the plan for every formula and every "checked
against" table that names it; recompute those rows with the new value (a five-line script or a hand table);
look specifically for a difference of two tabulated values in a denominator. And before restating a window or
count from the plan's prose, read the profile or code that declares it. Related:
[[a-limiter-is-silent-only-if-replayed]], [[mi24p-pitch-up-is-high-collective]].
