---
name: project-bl-b150-simple-break-phi-scale-floor-vs-level-bank
description: BL-B150 simple-break amendment traces cleanly against its stated "why" except one carried-forward constant (phi_ff_min_scale=0.3) that caps bank ease at ~12 deg, contradicting an unwithdrawn "may come off to level against real ground" answer
metadata:
  type: project
---

BL-B150's "simple break" rewrite (2026-12-03, plan.md "BL-B150 — simple break") replaced a large
break-only rule set with three ordinary goals (heading/height/speed) flown by the existing law, per
the user's own "Step back" and "Simple break, and what the law must be" messages. The plan is
unusually self-aware: it names almost every gap it leaves open (bank-gives-first not strict between
collective 0.8 and the stop; a hover break departing to 200 km/h; a low+250 break left off the card;
U55/U57 reversals) as risks in its own text, rather than leaving them silent.

**One exception, caught by reading the actual mechanism, not the plan's prose.** The plan's section
4 says real-ground bank easing goes "through the same `phi_scale`" used for collective-shortage
easing. That function's floor (`phi_ff_min_scale = 0.3`, `flight_profile.lua`) is unconditional —
confirmed by reading `flight_control.lua` lines 3714-3718 at the merged tip, not inferred from the
plan's text. So bank can never ease below about 30% of its target (~12° at a 40° entry), no matter
how urgent the terrain. This directly contradicts an **unwithdrawn** user answer from the same
sortie-feedback document, outside the withdrawn FB1-15 design: "If 30° of bank and full collective
are not enough to keep 100 m, may the bank come off further? ... yes, urgent terrain avoidance wins
always." The plan's Risks & Unknowns section lists several things it withdraws or leaves untested,
but never mentions this one — it is the one place a settled, still-live answer and the chosen
mechanism point opposite ways without the plan saying so.

**Why this was findable:** the task brief asked me to check "bank gives first" against the
collective-0.8 note specifically, which led to reading the actual `phi_scale` clamp in
`flight_control.lua` rather than trusting the plan's "the ordinary protection eases the bank" line.
The floor value (0.3) is stated in the plan's section 2 for a different reason (the collective-
shortage order discussion) and the reader has to carry that number over to section 4's terrain claim
to see the contradiction — the two sections never cite each other's number.

See also [[project_bl_b150_decided_question_silently_revised]] (a prior BL-B150 pass where a
different answer got silently revised) — this is a different shape: not a revised answer, but an
answer that was never reopened and a mechanism inherited unchanged from a different purpose without
checking it still satisfies the earlier answer.
