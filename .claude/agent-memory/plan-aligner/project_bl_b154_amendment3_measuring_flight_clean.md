---
name: project_bl_b154_amendment3_measuring_flight_clean
description: BL-B154 amendment 3 (Stage 0's two measuring flights, lift cell and state-factor rewrite) traced ALIGNED on both per-amendment and whole-plan checks — the two new formulas were purpose-built sane-values fixes, and the only live risk (sortie-15-magnitude case still bench-only) was already an open question from an earlier pass, not new
metadata:
  type: project
---

DCS World video game add-on. BL-B154 (one flight law for mode 1), amendment 3 (`45d26ccf`, 2026-12-04, after Stage
0's second measuring flight) checked against `plans/flight-law-one-law/alignment.md`'s OL1-OL22 and against the
2026-11-29/2026-12-04 whole-plan-check procedure. Verdict both passes: ALIGNED.

**The two formula rewrites in this amendment were purpose-built fixes for exactly the thing a plan-aligner would
otherwise flag.** The state factor `f` moved from `(alpha_0 - alpha_h)/(alpha_0 - alpha_level(V))` to
`1 + (alpha_level(V) - alpha_h)/alpha_span` (fixed 4.5 deg span) *because* the old denominator would have divided by
0.7 deg at 150 km/h once the measured level-angle table replaced the first-cut one — the plan's own prose names this
("the old line divides by alpha_0 - alpha_level, which at 150 km/h would be 0.7 deg"). The step-pacing rule (every
rate bound becomes rate x the step's own time, capped at 0.05 s) exists because a long frame (65 ms measured) would
otherwise let a rate-bounded control move 1.7x its nominal per-step amount. **How to apply:** when an amendment's
stated reason for a formula change is itself a "sane values" argument (a division that was about to go unbounded,
a step that was about to buy an oversized movement), check the fix actually closes the gap by the formula, not by
the plan's description of it — here it did, cleanly (fixed-span linear form, time-based cap).

**The new state-dependent quantity, checked for the BL-16 shape, came out the right direction.** The lift cell
became `6.5 * cos(bank) * cos(nose)` (floored at 0.5 of the product) instead of a fixed constant, feeding both
"lift available" (1.4) and `alpha_h` (1.7a). This makes the law progressively *more* conservative about how much
lift a given collective movement buys as bank or nose angle grows — the opposite of BL-16's uncapped-branch shape,
and consistent with [[project_bl16_design_batch_avoids_cause_a_shape]]. The one disclosed side-effect (the height
reference's jerk is deliberately *not* re-derived to match the new, larger nominal lift cell, so it undercounts by
about 15% in level flight) is also a cautious-direction choice, stated as deliberate in the plan's own prose.

**The one real open item carries forward from an earlier pass rather than being new.** The prior Plan check (same
date, before amendment 3) asked whether the toy/bench replay (test o4) is an acceptable go/no-go for the sortie-15-
magnitude case (a raise ending above 0.85 collective while sinking). Flight 2 tested the same mechanism's direction
and sign at 275 km/h with *modest* collective movement (+-0.15 to +-0.3) and it held — real evidence the stick-
leading mechanism works — but `stage0-analysis.md`'s own F6 table says the actual sortie-15 magnitude is "not to be
flown on purpose," bench gate only. **How to apply:** real flight data that tests the *same mechanism* at a *lesser
magnitude* than the dangerous case strengthens confidence but does not close an open question about the dangerous
case itself — check the magnitude, not just the sign/direction, before treating a flight as having answered a
bench-vs-flight question.

**Minor, not a finding:** a redrawn diagram's caption ("bench gate run again before cards 3 and 5") was accurate for
card 3 (the build table says so explicitly) but card 5 instead has its own independent abort criterion (control left
under 0.4 ends the card) rather than a literal re-run of test (o4) — flagged as a caption looseness, not a safety gap,
since the card has an equivalent live gate.

Related: [[project_bl_b154_whole_plan_self_audited]], [[project_bl_b154_amendment2b_fmax_not_backpropagated]] (the
f_max stale-prose fix this check verified was actually applied before amendment 3, by grepping "78.5"/"83.5" across
the current plan rather than trusting it was done).
