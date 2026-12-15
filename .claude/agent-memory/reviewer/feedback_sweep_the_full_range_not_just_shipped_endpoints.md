---
name: sweep-the-full-range-not-just-shipped-endpoints
description: when a fix is parametrized over a continuous range, probe interior/adversarial points too, not just the shipped test's own sample values
metadata:
  type: feedback
---

A shipped test parametrized over a range (e.g. `test_two_sheets_side_by_side_each_keep_their_own_
meridian`'s `start` in `{0.0, 14.0}`, the two endpoints of an 0-14px gap between doubled lines)
proves the fix works *at the points the Implementer thought to check*. It does not prove the
mechanism is robust across the range, or against a decoy placed inside it.

**Why this matters**: on `plans/hq-chart-layers/review-graticule-reader-2.md`'s review of RC-4's
`_settle_doubled_meridians`, re-running the same scenario at `start` in `{3.0, 7.0, 11.0}` plus a
same-ink decoy placed exactly at the gap's midpoint was the only way to actually find out whether
the mechanism's own logic (tick-derived `x`, `own = max/min(lines)`) was doing real work or just
happened to agree with the two shipped sample points by construction. It held in every case tried --
a genuine, reassuring result, not assumable from the shipped test alone.

**How to apply**: when a reviewed fix is naturally continuous (an offset, a gap, a threshold) and
the shipped test only samples a couple of points (often the two most obvious ones), spend a few
direct reproduction scripts sweeping the interior and the adversarial extremes before concluding the
fix generalizes. This is cheap (same test harness, different parameter) and is exactly the kind of
check that catches a fix that works by coincidence at the tested values.
