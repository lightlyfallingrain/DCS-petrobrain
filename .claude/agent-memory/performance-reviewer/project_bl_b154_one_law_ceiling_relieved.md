---
name: bl-b154-one-law-ceiling-relieved
description: BL-B154 Stage 8 (second flight law removed, the one law is now the only law) dropped flight_control.lua's main chunk from 175-176/200 locals to 134/200 (67%) and moved the law itself into its own flight_law_one.lua module (37/200 main chunk, 99 small functions) -- the compile-time ceiling escalation tracked across five prior entries (bl16-law-update-local-ceiling-escalated) is relieved by this batch, re-measured independently with luac5.1 -p -l -l, 2026-12-15
metadata:
  type: project
---

Five prior entries (`bl16-law-update-local-ceiling-escalated`) tracked `flight_control.lua`'s
main-chunk local count escalating across BL-16/BL-B147/BL-B150 (139 -> 145 -> 153 -> 153 ->
171-176 -> split to 150 -> grew again to 162 -> simple-break removal to 147/175). BL-B154 Stage 8
("today's flight law removed", the one law flies every take) is a much larger version of the same
kind of relief: it deletes the entire second law (~3700 lines) out of `flight_control.lua` rather
than splitting one function. Re-measured independently with `luac5.1 -p -l -l` on the BL-B154 tip
(not taken on the implementation note's word):

- `flight_control.lua` main chunk: **134/200 (67%)**, down from the pre-branch 175-176/200 — the
  dispatcher/estimator/output-write scaffolding that remains, no law logic.
- `flight_law_one.lua` (new file, the one law's own module, 2883 lines, 99 functions): main chunk
  **37/200 (18.5%)**. `M.update` (the per-step function, the direct analogue of the old
  `law_update`): well under both ceilings by the same measurement.
- `run_active_frame`: **37/60 upvalues**. `run_flight_control`: **40/60 upvalues**. Both down from
  this role's last BL-16 measurement (34/60 and 38/60 respectively, `bl16-lv3-hover-blend-bounded-
  scalar-cost`) despite nine amendments' worth of law features landing in between — the law's own
  growth stopped pressuring `flight_control.lua`'s frame functions once it moved to its own file.

**Lesson for next time:** when a long escalating-ceiling thread (tracked across many small
amendments) is followed by one architectural removal/extraction stage, re-measure before assuming
the trend continues — a removal stage can undo several prior stages' growth in one pass, and the
right verdict changes from "overdue for a split" to "relieved, ordinary MONITOR." Don't carry the
"overdue" framing from the prior entries into a review of a stage that structurally changes the
premise; check the number again.

See [[project_bl16_law_update_local_ceiling_escalated]] (the thread this closes, not deletes —
re-open if `flight_law_one.lua`'s own `M.update` starts climbing the way `law_update` did),
[[project_bl16_lv3_hover_blend_bounded_scalar_cost]] (the prior upvalue baseline this beats),
[[project_bl16_m3_terrain_projection_wrong_frequency]] (the per-frame-allocation pattern still
worth watching for in this file, unaffected by this entry).
