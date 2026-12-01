---
name: removing-a-ratchet-can-remove-an-accidental-damper
description: BL-16 flight law -- a fix that removes a one-way drift (ratchet) can also remove the accidental damping it gave; probe the OPPOSITE side (highest point after a disturbance), which neither plan nor implementer measured
metadata:
  type: feedback
---

When a fix removes a one-way drift, measure the side it was drifting away from. The bug that
caused the drift may also have been damping something.

**Worked case (sortie 14 design pass, 2026-12-01).** Item 2 (a) re-based the vertical
feed-forward follower across a floor-protection closure. That removed the sag: before, each bind
and release took a little collective off, and the height stuck at 47 m holding "altitude 50".
- The plan's table and the implementer's log recorded only two numbers for a gust: the lowest
  point, and the height 30 s later.
- I probed the highest point after a −6 m/s, 6 s gust at "altitude 50" instead.
- Base law: 52.9 m. Tip, shipped: 57.4 m (+14.8 %). Tip with U48 off: 59.9 m. Tip without (a):
  50.4 m.
- So the old ratchet had been eating the floor arrest's surplus collective at every release. The
  re-base handed that surplus to the routine law intact, and the aircraft ballooned past the
  user's 10 % rule.
- Every test passed, because no test asserted the high side.

**Why:** the user's altitude rule is two-sided: temporarily within 10 % is fine, past it is a
defect (auto-memory "Altitude tolerance"). A fix that is judged only on the side of the defect it
fixes can trade one violation for the other.

**How to apply:** for any BL-16 change to how protection hands back to the routine law (the
follower, `w_ref` re-seeding, a window or gate change):
- Run one disturbance scenario, and record its lowest point **and** its highest point.
- Compare both against the base law, and against the tip with the change mutated out.
- The plan's prototype tables are not on file
  ([[feedback_plan_prototype_scenarios_are_not_on_file]], implementer), so build the probe from
  `_S12_PLANT_LUA` (`law._s12_run`).

Related: [[feedback_fix_shape_needs_a_disturbance_and_wrong_input_probe]].
