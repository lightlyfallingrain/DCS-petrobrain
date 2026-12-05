---
name: bl-b154-amendment5-u80-not-wired
description: BL-B154 amendment 5 traced ALIGNED with one gap -- U80 (answered) never reaches the build steps, Files Changed list or next card's go criteria
metadata:
  type: project
---

DCS World video game add-on. BL-B154 (one flight law for mode 1), amendment 5 (2026-12-05, card 1's pedal/bank
roll-out fixes: D5-1 turn pedal, D5-2 bank lead, D5-3 narrowed `beta_rest` gate, D5-4 pedal-with-raise values,
D5-5 lift-row shortfall measured, D5-6 speed-plan easing behind a bench gate). Both per-amendment and whole-plan
checks: ALIGNED, with Finding 1 carried into both.

**The gap, and how it was found.** The Decisions text says plainly: *"U80 yes ... so `speed_accel_cap_mps2` goes
from 1.4 to about 0.9 m/s² (the build sets the exact value...)."* But grepping the plan's own "Amendment 5, the
order of this continuation" (a)-(j) list, the "Files Changed" section for amendment 5, and 1.15 (6)'s next-card
go criteria for the literal constant name turned up nothing outside the Decisions paragraph itself. The plan's
own Risks section even treats U80 as a fallback for D5-6 ("if [D5-6] is not built... U80's answer would be the
simpler cure") without noticing U80 itself was never wired into a build step. **How to apply:** when a Decision
is answered mid-amendment and the amendment's own Risks text leans on it as a fallback for a gated mechanism,
grep the literal constant/value name through the build-order list, Files Changed and the go-criteria table
separately — an answered Decision referenced only in its own paragraph is the exact shape of "answered but not
backfilled" ([[project_bl16_m3_answered_decision_not_backfilled_into_risks_card_tests]], the first time this
shape was caught, there for a different plan).

**Second half of the same finding, worth checking on any shared constant:** `speed_accel_cap_mps2` is not
scoped to `one_law` — it lives at the top of `flight_profile.lua` and both `flight_control.lua` (today's
still-default law) and `flight_law_one.lua` read it. A Decision answered "for BL-B154" that names a shared
constant silently retunes the law the player is actually flying today too, unless the plan says otherwise. The
plan did not say otherwise. **How to apply:** when a plan's Decisions section recommends changing a named
constant, check (grep) whether that constant is scoped to the new mechanism's own namespace/block or shared with
the thing being replaced — a plan silent on scope for a shared constant is a question for the user, not an
assumption either way.

**What traced clean on this pass (for calibration):** D5-1/D4-3 ball-pedal pair (feed-forward position term
added alongside existing damping/ball-centring, not replacing it — checked against the formula's own "only its
change moves the pedals" wording); D5-2/bank-limit pair (the plan tried the symmetric lead on the bench, found
it overshot the limit by 3.4-4.1°, and explicitly restricted the shipped mechanism to one-sided for that reason
-- a case where the architect already did the whole-plan check's job and said so); D5-5's shortfall and the next
card's 2 m go-criterion (the criterion's "if it isn't fixed" failure mode and its number are stated in the plan's
own Risks section, so disclosed rather than silent -- not a Finding under the evidence rule, same shape as
[[project_bl_b154_amendment4_heading_steering_clean]]'s D4-1 sibling gap, which amendment 4's own mid-build scope
change ("D4-1 is built for speed and height as well as heading") closed without a further plan-aligner pass
needed -- worth noting in the next check rather than re-deriving).
