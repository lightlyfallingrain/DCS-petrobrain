---
name: bl15_probe_amendment_me_fly_unprobed
description: BL-15 Stage 2 probe amendment traced clean; a probe's own "not flown" footnote wasn't cross-referenced against an already-answered user question (Q11) in Risks.
metadata:
  type: project
---

BL-15 Stage 2's post-Stage-0-probe amendment (content from the DCS temp copy, reuse key from the
original's bytes, carrier starts out of scope) traced ALIGNED against every E1–E11. Two findings,
both documentation gaps rather than behavioural ones:

1. The one excluded case (a carrier hot start where the original and temp copy disagreed on
   cold/hot/air) is in fact handled correctly by the amendment itself (reading start-kind from the
   temp copy, the file DCS actually flies), not by any special-casing — the plan's "not designed
   for" phrasing reads as if unhandled when it isn't. Worth one Risks line saying so.

2. The probe's own table footnote says "Mission Editor 'Fly' was not flown" — an unprobed start
   path the earlier research note had flagged as possibly returning the temp copy where the
   original path was expected. The plan's Risks section, after the probe, claims the file-identity
   question is "resolved" without carving out this exception. But the gap is already closed
   elsewhere: the plan's own decision table records Q11's answer — the user starts missions from
   the mission menu, never ME "Fly". The Risks section just doesn't say so.

**Pattern for next time:** when a probe (or any evidence-gathering step) explicitly lists which
cases it tested and one case is named as untested, check whether an *already-answered* user
decision elsewhere in the plan closes that gap before treating it as an open risk — and if it does,
flag it as a one-line Risks cross-reference, not a Finding that blocks the verdict. The absence of
the cross-reference is the gap, not the absence of behaviour.

See [[project_bl16_vocabulary_grep_stopped_one_layer_short]] for the general shape (a check that
stops one hop short of where the actual answer lives).
