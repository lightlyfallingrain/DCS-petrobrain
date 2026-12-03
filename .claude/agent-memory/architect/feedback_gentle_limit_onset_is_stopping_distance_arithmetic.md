---
name: gentle-limit-onset-is-stopping-distance-arithmetic
description: BL-16/BL-B150 mode 1 breaks -- before promising a height limit "starts late" or "does not ease in an ordinary break", compute sink^2/(2a) against the budget; at 13 m/s of sink a 100 m budget is half gone to stopping distance at any comfortable arrest
metadata:
  type: feedback
---

When a plan says a soft limit on height (or any budget approached at a rate) "acts late" or "is not
a wall", work the stopping distance first: `d = rate^2 / (2 x arrest)`. In the BL-B150 plan
(2026-12-03) the break sinks about 13 m/s at 250 km/h; at the 1 m/s^2 the law assumed, `d` is 86 m
of a 100 m budget (protection fired with 23 m lost). At the pilot's measured 1.7 m/s^2 it is still
50 m. Any band added *outside* the stopping distance moves the onset earlier again; I had to put
the bank-ease and collective bands *inside* a ratio of `d` to what is left (0.8 to 1.2) to keep the
onset near 40 m lost.

**Why:** the goal check's finding 3 (a 30 degree turn every time) and the debug report's "fires
with 77 m left" were both this arithmetic, and my first two sketches reproduced the early onset
without noticing.

**How to apply:** for any budget-with-arrest design, write the table (rate, arrest, `d`, onset) in
the plan before the mechanism, and state what the remaining lever is if the onset is still too
early (here: the size of the collective drop, which sets the sink). Also: a lead for a law that
knows its own intent is made by lagging the actuator and letting the counter read the un-lagged
intent, with the shortfall computed before the lag. Related:
[[released-demand-is-not-a-held-actuator]], [[reproduce-the-threshold-arithmetic]].
