---
name: check-a-bench-metric-on-the-flight-it-describes
description: Before trusting a new bench metric's zeros (reversals, swings, nods), run it over the real trace it is meant to reproduce; and read a "level" value only from a steady window
metadata:
  type: feedback
---

A new metric written for a bench gate must first be run on the flight it describes. BL-B154 amendment 5
(2026-12-05): a nose-reversal counter written for D5-6's gate read **0** on every toy run; run over card 1's trace
it also read 0 where the plan counted three nods (-14, -4, -14, -7 deg). The bug: starting with no direction, it
tracked one extreme both ways, so the extreme followed every sample and never got 2 deg away. Fix: while undecided,
keep the highest and lowest separately. Had the gate been closed on the toy's "0", the conclusion would have been
right for the wrong reason.

Same session, same shape: a "level nose at 250 km/h = -6.0 deg" read off the trace was a climb back after the nod;
the steady hold read -4.6. It nearly moved a tuned constant by 0.1 m/s^2.

**Why:** a counter or a reading that returns "nothing" is the negative-space case — the same observable as "the
code never ran" (implementer role, "Show the red").
**How to apply:** for any bench metric that a gate or a go criterion rests on, run it on the real log where the
answer is known before reading it on the toy; for any "steady" value, take it from a window 30 s or more after the
last change. [[counterfactual-restore-method]]
