---
name: bl-b154-amendment8-sideslip-function-of-speed
description: BL-B154 amendment 8 (D8-1 function replacing the learnt sideslip-at-rest number, D8-2 trim, D8-3 take behaviour open as U87) traced ALIGNED on both passes; a function satisfied both U86's own falsifying condition and the user's separate "don't build the table" direction at once
metadata:
  type: project
---

DCS World video game add-on. BL-B154 (one flight law for mode 1), amendment 8 (2026-12-06, cards 5/6's own
Verdict named the cause: after a speed change the nose stands 6-10 deg off the heading for 30-40 s while the law
holds its heading, because `beta_rest` (the sideslip at rest) was one learnt number that takes time to re-learn
after the speed it was learnt at changes). D8-1 makes it a function of speed (256000/V^2 - 4.3 deg, V clamped to
150-320 km/h, fitted on 68 holds, 0.21 deg rms / 0.60 deg max residual) plus a learnt trim (D8-2, same D5-3 gate,
same 5 s, no bound of its own but a derivable one: trim = beta - beta_fn, |beta|<=20 (beta_max_deg) and beta_fn in
[-1.80, 7.08], so |trim| <= ~27.1 deg). D8-3 (take with ball out) is open as U87 with a stated recommendation (a).
No law code exists yet (grepped `flight_law_one.lua`/`flight_profile.lua`: no `beta_fn`/`beta_trim`/`beta_rest_a`
anywhere) -- this is a design-only pass, confirmed, not a review of shipped code. Verdict both passes: ALIGNED.

**The one thing worth noting for calibration: a card can trigger a user decision's own falsifying condition
without that decision being reopened, if a *different* already-standing user direction supplies the actual fix.**
U86 ("accept the 15-20s transient, don't build the table unless card 5 reads worse than 2 deg off for more than
20s") was answered before amendment 8, and card 5/6 did trigger that condition (nose 6-10 deg off for 28-40s).
The plan did not go back and ask to reopen U86, and correctly so: the fix built is a *function*, which the user
had separately and generally directed twice in the same session ("Yes, I agree to functions... Highly
recommended"; "That too is really a function of speed, not a table" -- about a different value, the lift loss).
A function is not the "per-aircraft table" U86's own text named as the alternative, so this reads as resolving
U86's symptom via a different, already-authorized mechanism, not as silently overriding U86's answer. Worth a
one-line confirmation question anyway, since U86's own alternative (the table) is now moot rather than withdrawn
in so many words.

**Checked by deriving the bound, not trusting the plan's "no bound of its own" framing**, same habit as
[[project_bl_b154_amendment7_sideslip_bound_and_speed_lag]]: D7-1's `beta_max_deg` (20 deg, unchanged) clamps the
trim's input, `beta_fn`'s own fitted range ([-1.80, 7.08]) bounds the other term, so `beta_trim = beta - beta_fn`
is bounded to ~27.1 deg by construction. The plan states this exact figure, so the "derive, don't trust" step
mostly confirmed the plan's own arithmetic here rather than finding daylight.

**U77 (crosswind) deferral checked for a real home, not just a disclaimer.** 1.18 (5) says the function reads
indicated airspeed and gives sideslip against the *air*; if the DCS export is against the *ground* instead, a
crosswind would bring part of the fixed creep back. This is correctly left open rather than assumed either way,
and "Cards stay in calm air until Stage 0's wind leg is flown" names a real, already-tracked item (Stage 0's
table, item (e), "not flown: the wind leg. It blocks nothing") rather than a dangling forward reference -- grepped
and confirmed the Stage 0 entry exists and names the same thing in three other places in the plan (1.13, 2278,
4619). This is the "a deferred row must name where it goes, and that target must itself mention the
expectation" rule from `docs/BEHAVIOUR_ALIGNMENT.md` working as intended.

**Grepped for the Cause-A shape (a protective mechanism whose input quietly includes a routine goal) and found
none, same conclusion as every prior amendment on this plan**: `beta`/`beta_rest`/`beta_fn`/`beta_trim` feed only
`psi_s` (the internal heading-steering quantity). Grepped amendment 8's full text (1.18, lines 3302-3537 of
`plan.md`) for `a_need`, `a_lo`, `left_i` -- zero hits. No cap removed or widened on any protective line.

Related: [[project_bl_b154_whole_plan_self_audited]] (why this plan's running self-audit habit makes most
per-amendment tracing confirmatory rather than discovery), [[project_bl_b154_amendment7_sideslip_bound_and_speed_lag]]
(the sibling case: a removed/derived bound checked against whether it ever feeds a protective line).
