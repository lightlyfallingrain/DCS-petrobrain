---
name: one-law-missing-value-and-rest-value-have-several-readers
description: BL-B154 amendments 14/15 (DCS video game add-on, one flight law, slow flight) - when a plan gives an estimate a "missing" rule or a "rest" value, list every reader of it and check they agree; a plan line "missing means no raise" plus "missing makes the clause false" built a no-exit descent, and a rest sideslip frozen at its 80 km/h value made two pedal integrators balance 4 deg off heading
metadata:
  type: feedback
---

For every estimate a plan adds a "missing" rule or a "value at rest" for, list **all** its readers in the plan
and state what each does with missing / with the rest value, side by side.

**Why:** amendment 14 (my own plan, 1.25) wrote two sane-looking lines in two different decisions: D14-7 "missing
pedal stop: the line is 0 (no raise)" and D14-8 "a missing reading makes its clause false". Each is safe alone;
together they are the one combination with no exit, and "missing" turned out to be the normal state (the learnt
stop is empty until the pedal is first pinned; the seam's comment "never nil" was false). Card 12 lost 220 m.
Same flight, same shape: the sideslip at rest was frozen at λ = 1 while the drift hold moved the real sideslip,
so the steered heading, the pedals' sideslip integrator and the hover yaw integrator disagreed about "rest" and
two integrators balanced with the nose 4° off (the products `weight × gain × error` matched to three digits in
the trace, which is how to recognise it).

**How to apply:** (1) before writing "missing means X", grep where the value is produced and ask whether missing
is a fault or the default at start-up; a code comment saying "never nil" is not evidence. (2) Any bound that can
refuse a control (a "no raise") needs its exit named in the same decision, and a test that the bound never
stands without the exit. (3) When a blend weight (λ) hands a control from one loop to another, check the rest
state is a fixed point of both loops at every weight, not only at 0 and 1. Related:
[[one-law-slow-flight-traps]], [[project_one_law_collective_takeback_read_ol_lim_and_pedals]].
