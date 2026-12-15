---
name: bl-b154-amendment17-removal-clean
description: BL-B154 amendment 17 (Stage 8, removal of today's flight law) traced cleanly against OL21/OL22/OL18; one scope mismatch found by grep between a table row and the U<n> it cites
metadata:
  type: project
---

BL-B154's Stage 8 (amendment 17, 2026-12-15) removes the second flight law and its seam now that the one
law has flown cards 1-13. Checked against OL21 (narrowed 2026-12-04 to three things: take/hand-back style,
terrain avoidance + radar altitude following, SAU) and OL22 (old stack gone at the end) — ALIGNED. Card 14
puts all three narrowed items on named rows (1/2/6, 3, 7-9) rather than re-flying the whole OL21 table, and
the silent fallback to today's law OL22 exists to retire becomes a refused take with cause `"no_law"` and no
new callout (OL18) — both explicitly named in the plan's own Risks section, not found by this pass.

**The one real finding was a grep, not a reading of prose.** 1.28 (2)'s table row lists four values under
"U116" (`max_accel_mps2`, `rotor_rpm_floor_pct`, `vrs_tight_ias_kmh`, `min_ias_kmh`), but U116's own text
(1.28 (9)) asks about only three. Grepping `body-layer/src/belief/flight_control.py` showed `MIN_IAS_KMH`
was already removed entirely under an earlier BL-16/lift-vector stage (LV-1, U1/U8) — the fourth name in
the table row is dead code from a different, already-closed decision, not part of what U116 asks. This is
the same shape as [[project_bl_b154_amendment2b_fmax_not_backpropagated]] and
[[project_bl_b154_amendment9_u90u91_not_backpropagated]]: a plan's own cross-reference between a table and
the decision it cites can drift even when both halves are individually correct — always grep the named
constant's current home before trusting that a table row and its cited `U<n>` describe the same set.

Also verified by grep: `law_stopping_height` (a function the plan keeps as shared "stays" code) takes a
parameter locally named `max_accel_mps2`, which could look like the shared code secretly reads the
body-layer wire value U116 proposes to delete. Both call sites actually pass `profile.alt_accel_cap_mps2`,
a different, one-law-owned value — a parameter-name collision, not a real dependency. Worth the extra grep
whenever a plan claims "only X reads this" and a same-named parameter exists elsewhere.

**Whole-plan check:** this plan runs a whole-plan check at or after nearly every amendment already (13, 14,
15 and 16 each carry one inline), so by amendment 17 there was no backlog to catch up on — a removal stage
adds no new mechanism, so the check reduces to confirming the deletion changes no earlier decision's
*meaning*, which the plan's own bench digest (bit-for-bit control writes, unchanged across every deletion
commit) already proves mechanically rather than by argument.
