---
name: bl_b150_stage2a_amendment_u60_u61
description: BL-B150 "Stage 2 (a) amended" (2026-12-03) correctly reopened a wrong-premise U-number under a new number instead of repeating the U55 silent-revision pattern; one of its two open decisions (U61) was a non-behavioural test-fixture choice that didn't need the user at all.
metadata:
  type: project
---

Stage 2 of BL-B150 was built (an all-flight nose-up-rate bound, decided as U56 "yes") before its
own replay against the flown traces showed both statements the question was answered on were
wrong: the bound was not "silent in every flight that passed" (it limited the stick in 0.3–9.0% of
ordinary flight at 150+ km/h) and "6°/s" was what the stick *asked for*, not what the nose
achieved (about 2–2.5°/s). `implementation-bl-b150-s2.md` ("Where the plan was wrong", items 1–2)
found this; "Stage 2 (a) amended" is the design fix, weighting the bound by Stage 1's own
`stick_lead` (near zero outside a lever raise) with a release while the nose falls.

**What it got right, worth recognising as the positive case:** the plan reopened U56 as a fresh
**U60** rather than silently revising U56's text from an unrelated remark — the exact shape this
project's own `project_bl_b150_decided_question_silently_revised.md` flagged in the same plan a
few hours earlier (U55 revised from a remark about speed-seeking, not nose depth). Here the old
decision's text is kept "for the record," the new question is narrower and names the evidence
(Card A's unflown A1 row) that will confirm or reopen it. **Lesson:** when a plan's own prior
memory names a bad pattern, check the next amendment in the same plan for whether it repeated or
avoided it — this one avoided it, and that is worth recording so the memory entry doesn't read as
a standing pattern when it was a one-time lapse that got caught and corrected.

**U61 ("one existing test keeps a changed test aircraft") is a different shape worth naming
separately:** both U60 and U61 were "fairly put" in the literal sense (premise correct, options
clear, pilot-readable wording) but U61 has no path to anything a pilot would ever see — it is
which toy-plant coupling one regression test uses. Root `CLAUDE.md`'s escalation rules ("a local,
reversible, non-product-affecting choice: pick one and proceed") would normally settle this
without asking. Not a plan-alignment defect (it doesn't misrepresent anything or touch an FB
expectation), but worth flagging when a plan's "Decisions Requiring User Input" list mixes a real
behavioural fork with an implementation-detail one under the same numbering scheme — the plan
check should say which is which rather than treating every U-number as equally the user's call.

See also [[project_bl_b150_decided_question_silently_revised]] (the earlier, bad-pattern case in
this same plan).
