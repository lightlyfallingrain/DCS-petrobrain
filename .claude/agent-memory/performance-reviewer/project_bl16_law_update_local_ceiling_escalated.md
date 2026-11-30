---
name: bl16-law-update-local-ceiling-escalated
description: law_update's Lua-5.1 200-local ceiling hit 171-176/200 (85-88%) after BL-16 "Fly it like the pilot" -- a split was escalated to Architect, not just monitored
metadata:
  type: project
---

`flight_control.lua`'s `law_update` (aircraft-layer) grew from 153/200 named-local-declarations
(2026-11-30 base pass, `plans/flight-lift-vector/performance-batch-2026-11-30.md`) to 171/200 by my
own count, 176/200 by the implementer's count, after the "Fly it like the pilot" feature plus its
fix round (`b0afed44..685c0c4a`). That single batch added more locals (+18 to +23) than the three
prior batches combined (139 -> 145 -> 153 -> 153 -> 171-176) — driven by several new near-
independent conditions (height-scaled break release, routine/fast altitude-cap split, pedal-margin
climb scale, braking-distance ceiling, two speed-up triggers, VRS taper).

**Why this matters beyond the usual runtime-cost checklist:** the 200-local limit is a Lua 5.1
*compile-time* hard failure, not a slowdown — crossing it breaks the build the moment the next
addition lands, mid-feature, with no graceful degradation. The prior pass's 90% (180/200) MONITOR
threshold is nearly spent after one batch.

**Decision this review made:** escalated to Architect as a split recommendation (verdict
"APPROVED — MONITOR, with one change request"), rather than just noting MONITOR again. The
candidate split points are the sub-computations that already read mostly from
`state`/`measured`/`profile` and write to `next_state` or a handful of named locals: heading/turn
shaper, altitude/terrain/floor-protection block, speed shaper + its two speed-up triggers,
pedal-ceiling/margin block — the same shape `law_terrain_w_floor`/`law_turn_rate_at_bank` (already
extracted helpers) use.

**For the next performance pass on this file:** re-measure the local count first thing (same
methodology: named `local` statements in the function body + 5 params, both ends of the diff
range) — if it has grown again without the split happening, that is no longer a MONITOR, it is
overdue.
