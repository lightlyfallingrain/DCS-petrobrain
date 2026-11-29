---
name: diagnostic-field-regression-lock
description: Judging whether a test asserting on a dbg_/diagnostic field is a sound regression lock, not a weaker stand-in for the real symptom
metadata:
  type: project
---

When a fix-round's regression test asserts on a `dbg_`-prefixed or otherwise "diagnostic" field
(e.g. BL-16's `dbg_terrain_w_floor`, added 2026-11-29 specifically because the real local was
otherwise unobservable from outside `law_update`), do not treat the `dbg_` prefix as a signal that
the field is cosmetic or a weaker lock than testing the downstream symptom (collective reversal,
`terrain_binding`, `w_ref`). Read the source at the assignment site: if `next_state.dbg_x = x` where
`x` is the *same local* an upstream branch decision already consumed (not a separately recomputed
shadow value), the diagnostic field is the authoring quantity of the defect, and testing it directly
is the more precise lock, one level closer to the root cause than the derived symptom — exactly why
`terrain_binding`/`w_ref` failed to distinguish the pre-fix and post-fix law for a single-frame
snapshot in this case (both landed on the same capped value regardless of which law fed it) while
the diagnostic field did.

**Why:** `plans/flight-lift-vector/review-2026-11-29-r3.md` — a single-frame test asserting on
`dbg_terrain_w_floor` left `terrain_binding` identically `False` pre-fix and post-fix (the gate
never actually flipped within that one frame), which on a skim looks like the test doesn't exercise
the real branch. Tracing `w_floor`'s one local through `law_terrain_w_floor` → the `terrain_binding`
`if` → `next_state.dbg_terrain_w_floor = w_floor` showed it was the identical value, so the test was
sound — mutation-tested (reverted Lua to the pre-batch commit) to confirm red, then green on the
fix, before writing the verdict.

**How to apply:** Whenever a review has to judge a test against a `dbg_`/diagnostic field (this
project surfaces several, usually added specifically because a real local wasn't externally
observable), trace the field's assignment back through the source rather than assuming diagnostic =
weaker. A genuinely separate/recomputed shadow copy would be the weaker case worth flagging; an
exposed original is not.
