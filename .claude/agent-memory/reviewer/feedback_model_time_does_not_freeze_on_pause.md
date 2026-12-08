---
name: feedback_model_time_does_not_freeze_on_pause
description: a plan/code comment claiming "a paused mission does not age X" where X is a model-time-based freshness clock is backwards -- DCS's LoGetModelTime keeps advancing during a pause, confirmed live and already on record; check any new "model time, so pause is safe" claim against that finding before accepting it
metadata:
  type: feedback
---

BL-B154 amendment 11 (D11-1, `plans/flight-law-one-law/plan.md` 1.21,
`review-stage1-amendment11.md`): the plan, the new code comment in `flight_control.lua`, and
`aircraft-layer/CLAUDE.md`'s new changelog line all state the same reasoning for why a link-lost
hand-back rule is safe across a DCS pause: *"model time ... a paused mission does not age the
lease."* This is backwards. `plans/aircraft-layer/implementation.md:272` already records, from a
live pause test: *"DCS's model clock (`LoGetModelTime()`) keeps advancing during a pause (~44s of
model time elapsed while paused) — Export.lua keeps exporting throughout."* Model time does not
freeze on pause; the real reason the rule is safe is that the inbound lease channel
(`poll_command_socket`) also keeps running every frame during a pause, so both sides of the
`t - fc_arm_last_t` subtraction keep advancing together. The conclusion (pause is safe) was
correct; the stated mechanism was not, and was wrong in a way that is one hop from this project's
own prior measured finding — a `grep`/`gq.sh` check for "pause" in `aircraft-layer/CLAUDE.md` or
`plans/aircraft-layer/implementation.md` would have surfaced it immediately.

**Why this matters beyond this one comment**: this project's model-time clocks (`arm_lease_s`,
now `link_lost_handback_s`, and any future one) are all vulnerable to the same false assumption
being copy-pasted forward, because "model time instead of wall time" is already the established
correct pattern here (it's what makes the *existing* `arm_lease_s` check correct) — so a reader
skimming for "did they use model time, good" can wave through a wrong second half of the same
sentence.

**How to apply:** whenever a new or touched comment/plan text asserts something about DCS
behaviour *during a pause* (freezing, not advancing, not exporting, etc.), treat it as a factual
claim to verify against `plans/aircraft-layer/implementation.md` and `aircraft-layer/CLAUDE.md`
(both record the live-tested finding) before accepting it — do not accept "uses model time" as
proof of "pause-safe" without checking what model time actually does on pause. This is the same
"X, so Y — read as two claims" habit this role's memory already names generally; this entry is
the concrete trap (pause freezes model time) worth checking by name since it is specific to this
project's own DCS integration and has already been measured once.

Related: [[feedback_check_the_premise_not_just_the_mechanism]] (same shape, different domain).
