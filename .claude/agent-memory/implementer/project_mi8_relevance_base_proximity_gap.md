---
name: mi8-relevance-base-proximity-gap
description: a plan's "near own route" geometry test can trivially pass through a shared departure field unless ground-phase waypoints are excluded — found while building MI-8's relevance filter
metadata:
  type: project
---

Building `filter/relevance.py` (`plans/mi-brief-prose/plan.md` Stage 3, MI-8): a "low altitude AND
within bubble radius of any leg of own_route" test looked correct in isolation, but **any other
own-side flight based at the same airfield as ownship will always have a waypoint sitting right at
that field** — and ownship's own route starts there too. So the test trivially passes for every
co-based flight through pure base proximity, regardless of where that flight actually goes. This
reinstates "same departure base" as a relevance signal through the back door even when the plan's
own explore notes explicitly rejected that exact test ("same base may launch very different
flights - no").

**Why: measure against the real mission before trusting a plan's worked table.** The plan's own
worked table claimed three flights should read "not relevant," but a literal implementation of its
four written tests, run against the real CSAR mission's actual bytes, produced a different answer
for all three — one was fixable (parked aircraft/ground-start waypoints), one stayed a genuine open
discrepancy (an orbiting CAP flight happened to be close to the route). Only hand-computing the
real geometry (writing a throwaway script against the real `.miz`, not reasoning from the plan's
prose) surfaced this — the plan's author had not run the numbers either.

**How to apply:** when a plan specifies a geometric/proximity relevance test against "own route" or
"own position," check whether the test's own anchor point (departure field, home base, a shared
waypoint) can trivially satisfy the test for *any* co-located entity, independent of the entity's
actual behavior. If the plan's explore notes/alignment doc already rejected a coarser version of
that same signal (e.g., "same base" alone), that's a strong hint the geometry test needs a
ground-phase/parking exclusion, not just a bubble-radius check. Exclude waypoints whose own
`action`/`type` marks them as a ground-start, parking, or landing point from "is this
flight operating somewhere" tests — but never from an order test or a destination-matching test,
which have independent reasons to look at exactly that waypoint.

See [[feedback_verify_state_not_the_account_of_it]] (root project memory) — this is a geometry-flavoured
instance of the same lesson: trust the measured bytes over the plan's narrative account of what the
bytes should produce, and report a disagreement rather than silently patching toward the plan's
stated expectation.
