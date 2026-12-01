---
name: plan-prototype-scenarios-are-not-on-file
description: A BL-16 plan's toy-plant table gives results, not the scenario; reconstruct it by matching the "now" column on the base law before writing a threshold test, and check the count is not scenario-fragile
metadata:
  type: feedback
---

Architect prototype tables in `plans/flight-lift-vector/plan.md` ("10 min hold: floor protection
on / toggles 54.2 % / 660") come from scratch copies that are never committed, so the scenario
behind a number (take collective, gust timing, ground shape) is not on file. On the sortie 14
design pass (2026-12-01):

- A level take at trim holds "altitude 50" perfectly (0 binds), nothing like 54 %. A take with the
  collective 0.05 under trim gave 54.3 % on the base law — the match — and its "after" lowest
  (49.61) then equalled the plan's exactly.
- Counts were fragile even then: (a)+(b) gave 37 edges against the plan's 14 and its "at most 30"
  test bound; a take 0.1 under trim gave 498. Heights were robust.
- The 6 m/s gust recovered on the base law in my reconstruction (plan: stuck at 47.0), so that
  test case was not red before the fix.

**Why:** a threshold copied from the plan onto a guessed scenario either fails for no defect or
passes vacuously, and both look like results.

**How to apply:** before writing a plan-named threshold test, run the scenario on the base law and
match the plan's "now"/"before" column first; report the reconstruction. Prefer the robust
quantity (a height, a sign, zero vs non-zero) over a count when they disagree, and say which plan
number did not reproduce rather than retuning the bound. Related:
[[cite-what-was-counted-not-just-how-many]].
