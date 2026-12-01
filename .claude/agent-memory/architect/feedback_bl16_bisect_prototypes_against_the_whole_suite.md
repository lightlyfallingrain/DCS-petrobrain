---
name: bl16-bisect-prototypes-against-the-whole-suite
description: BL-16 mode 1 law design passes - run each prototype part alone through the whole aircraft-layer suite and through the M3 reference law before recommending it; three briefed fix shapes were wrong or unsafe when measured (2026-12-01 sortie 14 design pass)
metadata:
  type: feedback
---

When designing a change to `flight_control.lua`'s law, build each candidate part as a separate
text patch on a scratch copy, run the scenario files **and the whole flight-control test suite per
part**, and run the same scenarios on the reference law the brief names.

**Why:** in the sortie 14 design pass (plan section "Sortie 14 design pass (2026-12-01)") the
measurements overturned the briefs three times:
- Finding 6 was briefed as a `w_ref` wind-up at the hand-back. Tying `w_ref` at the hand-back
  changed nothing. The cause was the vertical feed-forward follower (`u_c_vff`): its rises were
  dropped while a protective gate was closed and its falls were added after. Re-basing it fixed
  the defect alone.
- The wide form of that fix (re-base on every gate closure) looked cleaner and failed
  `test_power_limited_climb_shares_the_power`; only the per-part suite run showed it.
- For 3c, "let the hold lower the collective while climbing" cut the roll-out balloon in my own
  scenarios and failed five `TestLV2ReworkRealAircraftNeverCrossesTheFloor` cases, one by 17 m.
- The M3 reference law (`6f77c712`), briefed as the target behaviour, itself overshoots a crest
  by 12-25 %; a prototype judged a failure for 26 % was no worse than the reference.

**How to apply:** scratch tree = a copy of `aircraft-layer/` (tests resolve the law by relative
path, so `pytest tests -k flight_control` in the copy tests the scratch law); a patcher that
asserts each replacement matches exactly once; one scenario file per item. zsh does not word-split
`$v`, so pass patch specs as separate arguments. Report the rejected variants with their numbers
in the plan; they are what stops the next pass re-trying them.
