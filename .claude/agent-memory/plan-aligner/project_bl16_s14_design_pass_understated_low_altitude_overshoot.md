---
name: bl16-s14-design-pass-understated-low-altitude-overshoot
description: BL-16 sortie-14 design pass (U48-U50) — a disclosed "about 30 m" bound was a mid-table figure; the measured worst case (67.5 m from a 50 m floor) was 35% over the floor, not caught by comparing absolute metres across different floor heights.
metadata:
  type: project
---

BL-16's sortie-14 design pass (item 3, break hold against floor protection) asked the user to
accept "he may climb up to about 30 m after roll-out" (U50). The plan's own prototype table had a
row the summary didn't carry forward: a break entered near a 50 m floor ended the post-break
climb at 67.5 m — +17.5 m, **35%** over the floor — well past the "about 30 m" figure quoted in the
decision text, and past the 10% floor-dip tolerance the user had just set in the *other* direction
("10% also for the floor, temporarily... we have to be extremely low for even individual meters to
matter").

**Why this is easy to miss:** the plan's table reports deltas in absolute metres across rows with
very different floor heights (50 m, 120 m, 200 m). An absolute "about 30 m" reads as roughly
consistent across the table (17.5, 31.8, 9.75, 6.75 m rows) until converted to a fraction of the
relevant floor/goal height — at which point the 50 m-floor row is the worst by a wide margin, in
exactly the low-altitude zone the user's own words (twice, independently) named as the one where
metres matter most. [[project_bl16_altitude_tolerance_rides_onto_floor_crossing]] is the sibling
case: a tolerance rule written in percentage terms gets silently misapplied if the comparison stays
in metres instead of converting back to the same percentage frame it was stated in.

**How to apply:** when a plan's own prototype table reports a residual, overshoot or dip in
absolute units across rows at different altitudes/floor heights, recompute each row as a fraction
of its own floor/goal before accepting the plan's single headline number ("about X metres") as the
bound to put in front of the user. Cross-check against any settled altitude-tolerance or dip rule
stated in percentage terms — a worse-in-percentage, better-in-metres row is the one that slips past
a metres-only read.
