---
name: project_bl_b154_amendment2b_fmax_not_backpropagated
description: BL-B154 amendment 2b changed f_max 4->2 in the formula/bounds table/test but left five other unmarked prose/table spots asserting the old value — grep caught it, matching the LV-1/lift-vector pattern.
metadata:
  type: project
---

BL-B154 (one flight law), amendment 2b (main loop, 2026-12-04, `563f1e0a`..`cc37a2c3`) changed the engine
factor's `f_max` from 4 to 2 and the spooled-down raise floor from 0.1 /s to 0.2 /s. The amendment's own
"Where" column named exactly what it touched — "1.12 formula; constants; bounds table; section 4 row; test
(r); Risks" — and all of those were in fact correctly updated.

But grepping "78.5" and "0.1 /s" across the whole plan found five more live, unmarked spots still asserting
`f_max` 4 and the old range (86% to 78.5%, factor stops at 3/81% and 4/78.5%): 1.12's own "What it says" /
"No threshold, no step" / "One engine out" / "against today's rule, in numbers" prose (right next to the
corrected formula), the Protections table's V43 entry (its *current*, un-superseded "amendment 2a" text, not
one of the clearly-labelled superseded blocks below it), and a decision-log row. None of these were in a
dated before/after comparison table (those are fine left as history) — they read as live design description.

**Why:** an amendment's own "Where" column is a claim, not a fact — the same shape as
[[project_lift_vector_u8_floor_removed_but_not_grepped_everywhere]] and
[[project_bl16_lv1_amendment_rpm_correction_not_backpropagated]]: a numeric correction lands in the
formula/bounds-table/test (what an implementer actually builds from) but not in every prose paragraph or
summary table that states the same number. The formula and tests being right meant no shipped behaviour was
wrong — this was a documentation-consistency CONCERNS, not a MISALIGNED.

**How to apply:** whenever an amendment's own "Where" column lists specific sections, grep the changed numbers
across the *whole* plan file rather than trusting the list — check especially (a) prose immediately following
a formula/constant box, which often restates the constant in words, and (b) a second summary table describing
the same mechanism elsewhere (here, the Protections table duplicates 1.12's rotor-RPM description). A location
is safe to leave stale only if it sits inside an explicitly dated before/after comparison table.
