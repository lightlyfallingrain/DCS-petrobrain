---
name: protective-trigger-compares-what-routine-will-deliver
description: BL-16 terrain trigger — a protective trigger must ask "will routine end this step short of the need, after its own band", not compare capped demands; and when a new term is blamed for a lockout, check whether the plain shaper already caused it on the base (2026-12-01)
metadata:
  type: feedback
---

A protective trigger that compares a capped protective demand with a capped routine demand goes
blind whenever routine sits on that cap. On BL-16's terrain trigger (`flight_control.lua`,
`law_altitude_shaper`) two things put it there: `w_tf`'s slew (the reported defect, s14) and the
shaper's own demand during any commanded climb. The second is older: the base before s14 showed
75–716 locked steps in a commanded climb toward a ridge, and nobody had looked.

**Why:** the brief named the new feed-forward as the cause. It was one of two routes to the same
fault, and a patch aimed at the named term (subtract the slew) would have left the larger one.
The fix that held was a statement about rates: bind when the ground needs a climb (`w_floor > 0`)
and routine's reference after this step, inside its band (`min(w_ref + a·dt, w_hi)`), is below it.
Leaving the band out (comparing accelerations only) made protection flicker 36–126 times per
climb, because the routine band snapped the reference back on every release.

**How to apply:**
- For any routine/protective pair, write the trigger as "what will routine deliver" against "what
  is needed", in the unit the need is stated in. Include every later routine clamp (band,
  ceiling) that would take the value back.
- When a lockout is blamed on a new term, run the base with the term's cause replaced by the
  plain shaper at its cap (a commanded climb, a hard arrest) before designing.
- Gate a new protective clause on the sign that makes the need real (`w_floor > 0` here), and
  leave the other side bit for bit. That kept every off-value digest unchanged and kept
  "flat ground needs no avoidance" true.
- Count on/off edges in the probe, not only the lowest height. Related:
  [[routine-feedforward-saturates-capped-protective-trigger]] (reviewer),
  [[bl16-bisect-prototypes-against-the-whole-suite]].
