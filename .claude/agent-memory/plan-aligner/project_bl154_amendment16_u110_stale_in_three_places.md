---
name: project_bl154_amendment16_u110_stale_in_three_places
description: BL-B154 amendment 16 (break speed goal) — U110's revision landed in one trailing paragraph and stayed stale in the diagram, the Decisions-block preamble (twice) and a test's literal worked case
metadata:
  type: project
---

Amendment 16 (Stage 5, breaks) built D16-1 from the explore answer ("accelerate to 200 km/h if below,
hold current speed if faster") using instantaneous IAS. U110 then asked whether "current speed" meant the
*stored* speed goal rather than IAS, and the user answered yes — "keep the current set speed goal." The
main loop wrote this revision as a single trailing paragraph after the Decisions block.

Four other places in the same `1.27` section still state the pre-revision, IAS-based rule verbatim:
Diagram 19's `BG` node ("speed: 200 km/h or his speed now, the larger"), the Decisions-block preamble (both
where it appears), and test (dk)'s own worked case ("At 230 km/h with 250 km/h stored: 230 km/h" — the
IAS-based answer; the revision gives 250 km/h, the stored goal). U113 ("are Diagrams 19–22 the design?")
was answered "yes" in the *same* verbatim answer block that revised D16-1, so the diagram just approved by
the user was already wrong on the point that same answer changed.

**Why this keeps happening:** a revision written as a trailing note, appended after the decision it
changes, reads as closing the loop — but nothing scans the rest of the section for the formula it just
replaced. This plan (`plans/flight-law-one-law/plan.md`) has now produced this exact shape four times:
amendment 9's U90/U91 (speed-for-ground number stale in six places), amendment 10's U95 (performance-ceiling
reframing stale in four), amendment 14's D14-7 (sink-rate bound asserted equivalent to something the code
didn't show), and now amendment 16's U110. See also
[[project_lift_vector_u8_floor_removed_but_not_grepped_everywhere]] and
[[project_bl16_lv1_amendment_rpm_correction_not_backpropagated]] for the same shape on other plans.

**How to apply:** whenever a plan amendment's answer block revises an earlier decision (`D<n>-<m>`) rather
than answering a fresh question, grep the whole plan section for every other place that decision's formula,
number or worked example appears — not just the one paragraph that states the revision — before marking it
met. A diagram the user "approved" in the same answer block that revised the thing it draws is not evidence
the diagram is current; check it anyway.
