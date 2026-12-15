---
name: bl-b154-amendment7-sideslip-bound-and-speed-lag
description: BL-B154 amendment 7 (D7-1 rest-sideslip bound removed, D7-2/D7-3 acceleration-age and speed-trail corrections) traced ALIGNED on both passes; U86's 15-20 s re-learning transient is correctly left open, not silently built as the answer
metadata:
  type: project
---

DCS World video game add-on. BL-B154 (one flight law for mode 1), amendment 7 (2026-12-06, card 4's own
"Verdict" named two faults — nose 4 deg short of heading at 150 km/h, and the 150->250 km/h speed-up reversing
the nose three times against U79's "at most once"). D7-1 removes the second clamp on `beta_rest` (was bounded to
+-3 deg on top of the 15 deg sideslip clamp) and raises `beta_max_deg` 15 deg -> 20 deg; D7-2 dates the measured
forward acceleration to the nose's own moment (`accel_age_s`, bounded to the aircraft's own 6 deg/s nose-rate
limit); D7-3 compares the measured speed against the plan trailed by `speed_trail_s` (1.0 s = 1/k_att) instead
of the plan's instantaneous value. Both per-amendment and whole-plan checks: ALIGNED, no blocking findings.

**Why this traced cleanly, and what made it worth checking carefully anyway.** The plan's own 1.17 (1)/(2)
measures the cause before building anything (e.g. "only the bound binds" -- the D5-3 learning gate was already
open through every 150 km/h hold; the nod's three parts are each measured in degrees and matched 1:1 against the
toy). Most of the per-amendment trace confirmed this self-diagnosis against the card-4 flight doc rather than
finding something new -- same shape as amendments 2b/3/4/5/6 (see [[project_bl_b154_whole_plan_self_audited]]).
The one thing worth checking by hand rather than trusting the plan's framing: whether removing a bound
(`beta_rest_max_deg`) could be the BL-16 "uncapped protective branch" shape. It is not, because `beta`/`beta_rest`
feed only the internal steering quantity `psi_s` (checked against the formula in the amendment-4 whole-plan
check, confirmed again here), never a protective or ground-avoidance line -- widening a routine mechanism's own
input bound (and only because the old one was sized from 200/250 km/h data and was too tight for 150 km/h) is a
different shape from uncapping a protective demand.

**U86 is the one open item, and the plan's own habit of naming a falsifying condition on the next card is why it
is a Question, not a Finding.** U86 asks whether the nose taking 15-20 s to re-learn the sideslip at rest after a
low-speed change is acceptable, with "accept for now, build the per-speed table only if card 5 reads worse than
2 deg off for more than 20 s" as the recommendation -- same pattern as U81-U85. This replaces a previously
*sustained* 4 deg offset (OL12's "a sustained offset fails") with a bounded, falsifiable transient, which is
itself the direction the goal check wants, so it reads as progress rather than a new gap -- but it is still
listed under "Decisions Requiring User Input," open, not folded into "already decided," and the per-amendment
check should carry it forward as a question rather than read the recommendation as a settled answer.

**What also traced cleanly (verified against formulas, not just prose):** D7-2's shift is bounded to
`nose_rate_max x accel_age_s` (0.9 deg), so a pitch-rate reading cannot itself become an unbounded demand; D7-3's
term is bounded (at most 2 s x 1.4 m/s^2 = 2.8 m/s) and zero at rest and at the goal, so it cannot become a
standing bias; both read U80's own-speed cap and D6's height-row "expected lag" shape unchanged, and the plan
states both of those non-interactions explicitly in its own text ("the plan's own acceleration is still asked in
full"; "The height row has the same shape... and is not changed").

Related: [[project_bl_b154_whole_plan_self_audited]] (why this plan's self-audit habit makes most per-amendment
tracing confirmatory), [[project_bl_b154_amendment6_height_clock_self_fixed]] (the sibling case of checking a
"closed" note's wording against what the mechanism actually does, here checked the other way: a removed bound
checked against whether it ever fed a protective line, and it does not).
