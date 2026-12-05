---
name: fix-round-can-codify-unresolved-conflicts
description: a review-fix pass that adds a comment+test for a flagged branch can make an unresolved plan conflict look settled, not fix it -- check what the comment claims against the plan's own test list, not just whether it was added
metadata:
  type: feedback
---

On BL-15 Stage 2 Stages 5-6 (`plans/bl15-mission-start/review-stage2-stages5-6.md`), the first
review pass flagged `_apply_route_result`'s error branch (unconditional `say_unable=True`, no
test) as "also worth fixing, lower severity" and suggested "add a test and a comment citing Q3's
rule". The implementer did exactly that -- comment added, mirroring `_apply_give_up_timer`'s own
documented reasoning, test added. On re-review this looked done. But reading the plan's own Stage
5 test list again ("MI unreachable on a hot start → log only") against E5 ("hot start ... announces
nothing") showed the *documented* behaviour directly contradicts an explicit, still-unmet plan
test-list item -- the comment cites one accepted decision (Q3, "say unable, early, regardless")
while silently overriding a second, equally accepted one (E5/Q2's hot/air silence) that the plan's
own Stage 5 line was written specifically to protect. Writing the comment did not resolve which
decision wins; it just made the pre-existing coincidence (shared with `_apply_give_up_timer`'s own
older code) read as deliberate.

**Why:** a "lower severity, add a test+comment" finding is easy to treat as closed once the test
and comment exist. But a comment that resolves a conflict by picking a side is not the same as the
conflict being resolved -- especially when neither accepted decision (Q2/E5 vs Q3/E7) was ever
asked about their *intersection*. The tell was that the plan's Stage 5 test list used a different
word ("log only") than what the code does ("say it regardless") for the same named case ("MI
unreachable on a hot start") -- a direct textual mismatch between the plan's own success criterion
and the shipped behaviour, not an inference.

**How to apply:** when a fix round closes a lower-severity finding by adding a comment citing a
named decision, re-check that decision's own exact wording against every *other* plan line that
names the same scenario (test lists, E-numbered expectations, Q&A table), not just against the
one branch being fixed. If two accepted decisions give different answers for the same named case
and the plan never asked about their conjunction, that is a stop-and-ask escalation
(`AGENTS.md` "genuine ambiguity about expected behavior"), not something either Implementer or
Reviewer should settle silently by picking the more recent or more specific-sounding one.
