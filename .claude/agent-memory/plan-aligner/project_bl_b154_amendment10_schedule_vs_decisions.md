---
name: bl-b154-amendment10-schedule-vs-decisions
description: BL-B154 amendment 10 — Decisions section says a mechanism "waits on the cause" while the Stage build order and Co-moving Fields treat it as already settled and first-to-build; and U95's reframing of a clamp number as "a sanity ceiling, not a performance limit" lives only in the Decisions section.
metadata:
  type: project
---

BL-B154 (flight-law-one-law) amendment 10, 2026-12-07: two findings, same underlying failure mode as the
2026-12-07 amendment-9 check's U90/U91 backpropagation gap ([[project_bl16_...]] is the BL-16 lineage; this one
is flight-law, not BL-16).

1. **A decision marked "open, waits on an external cause" in the Decisions section was scheduled as the
   first thing to build in the Stage/build-order section, with no gate named.** U94 asked why cockpit
   readings froze; the user's answer settled the diagnostic question (not the map) but explicitly left the
   mechanism's own choice (fly-on-bounded vs hand-back) "not answered... it waits on the cause," pending an
   investigator pass. Section 7 (stage build order) and the Co-moving Fields table both treated the
   fly-on-bounded mechanism as fully specified and first in the build order anyway. **Check:** when a
   Decisions section says a `U<n>`'s mechanism choice is still pending, grep the Stage/build-order section
   and the Co-moving Fields table for that mechanism's name — a plan can answer "no" in one place and "yes,
   build it first" in another, same amendment, same day.

2. **A user answer that reframes a clamp's number ("whatever the aircraft can deliver," not a fixed top) was
   written only into the Decisions section's prose.** Diagram, values table, bench-test assertions
   (`never above X`) and the Risks line all still state the number as the literal performance end, with the
   pre-answer Risks sentence ("U95 asks for the user's feel") never updated. The reframing — "named as a
   sane-values ceiling above what the aircraft can climb, not a performance limit" — is self-contradicted by
   the amendment's own measured data (aircraft already climbed above the clamp in the flight that produced
   the number). **Check:** when a Decisions section reframes what a number *means* rather than just its
   *value*, grep every other place that number appears for the same reframing, not just the digits.

Why general: the per-amendment check reads the Decisions section as settled and traces forward; the failure
is that other sections of the same pass were written (or left) before the answer landed and never
back-filled. The fix each time was mechanical (reorder a build step, or rewrite a formula/test to match the
stated reframing), not a new user decision.
