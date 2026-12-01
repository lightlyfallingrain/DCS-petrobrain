---
name: fix-shape-needs-a-disturbance-and-wrong-input-probe
description: Reviewer's own miss, BL-16 mode 1 full-law review 2026-12-01 -- two of seven "fix shapes" I wrote were wrong or incomplete (a floor-trigger threshold that lost the aircraft in the toy plant; a pedal "evidence of a pin" test that an unconverged write bias satisfies); run the fix shape in a scratch copy against a disturbance and against a wrong neighbouring estimate before writing it into a review
metadata:
  type: feedback
---

A fix shape written into a review is a design claim, and the Implementer builds it as written.
Before writing one for control-law code, run it in a scratch copy against (a) the finding's own
scenario, (b) a disturbance in the direction the guarded mechanism exists for, and (c) a wrong
value in every neighbouring estimate the new condition reads.

**Why:** in `plans/flight-lift-vector/review-2026-12-01-mode1-full-law.md` I gave seven fix
shapes. Two failed:

- **Finding 6** (floor protection chattering at a goal on the floor): I wrote "require an
  established sink, e.g. 0.5 m/s, before the floor binds". I had measured the chatter but never
  ran the threshold. The Implementer built it: the trigger chattered exactly at 0.5 m/s and the toy
  aircraft reached the ground; with hysteresis added, a -3 m/s disturbance at the floor sank to
  27.9 m against 46.5 m before. The real cause was different (the floor branch winds `w_ref` with
  no tie to the aircraft, and the hand-back to the routine shaper drops the collective), which a
  single disturbance run of my own shape would have shown.
- **Finding 1a** (pedal-ceiling belief walks down with no stop): I wrote "learn only when the
  intended pedal exceeds the measured pedal by more than `write_bias_settle_band`". That residual
  is also exactly what a write-bias error looks like, and a frame the ceiling learner claims is
  withheld from the bias learner. Found only at re-review: with the plant's offset 0.03 off the
  bias seed and no stop, the belief still runs 0.678 -> 0.30 in 90 s and takes 0.39 of right pedal
  with it. Flown bias values (0.320, 0.322) say this is unlikely, but my shape did not close the
  finding and I did not say so.

**How to apply:** when a review finding carries a fix shape, either mark it "untested shape, for a
design pass" or show the scratch run. For a learner or a trigger, the probe list is: the
no-evidence case, the real-evidence case, a disturbance in the protected direction, and each
neighbouring learnt value set wrong by more than the new condition's threshold. Related:
[[project_toy_plant_bound_tests_dont_prove_sign]].
