---
name: routine-feedforward-saturates-capped-protective-trigger
description: BL-16 s14 — w_tf's slew term inside a_ref_h pinned the capped-vs-capped terrain trigger at its cap, locking ground avoidance out for ~4 s on a late-seen ridge; this role approved item 1 without checking it (2026-12-01)
metadata:
  type: feedback
---

**My miss.** The s14 design-pass review (`plans/flight-lift-vector/review-2026-12-01-s14-design-pass.md`)
approved item 1 (`w_tf`, the routine early climb) and wrote "rank order holds" because the
terrain branch takes `math.max`. It never asked whether the *trigger* could still fire. The
trigger compares `clamp(a_terrain, ±alt_accel_cap)` > `clamp(a_ref_final, ±alt_accel_cap)` with
the unscheduled cap (1.0), and `a_ref_h` now carries `(w_tf - w_tf_prev)/dt` = the routine cap
(2.0 at 200 km/h) for the whole `w_tf` ramp (0 → 8 m/s, ~4 s). Strict `>` against a saturated
right side never fires, so protection is locked out exactly when a ridge on the track has just
appeared. The implementer spotted it as an aside ("0 binds while `w_tf` reached 2 m/s"); a
closed-loop toy-plant probe confirmed 120–163 locked steps on a ridge first seen at 300 m, 0 on
the pre-s14 base, and 5 m less clearance in one case (re-review section of the same file).

**Why:** "only raises" (`math.max`) and "can still engage" are two different properties of a
protective branch. A new feed-forward term added to the routine demand *before* a capped
comparison can make the comparison permanently false without ever lowering anything.

**How to apply:** whenever a change adds a term to the routine demand on the BL-16 vertical
axis (or any routine/protective pair), find every trigger that compares against that demand,
note which cap each side is clamped to, and run one late-onset protective scenario (the need
appears while the new term is moving) checking that protection binds. Straight-line toy-plant
ridges with a 1.5 km grid do **not** exercise it — protection binds kilometres out, before the
new term starts; reveal the ridge late. Related: [[cap-change-can-silence-a-downstream-limit]],
[[removing-a-ratchet-can-remove-an-accidental-damper]].
