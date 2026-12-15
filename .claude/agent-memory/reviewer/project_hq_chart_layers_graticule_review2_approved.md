---
name: hq-chart-layers-graticule-review2-approved
description: RC-4 graticule reader review-fixes commit (c2790003) approved; what was checked and the one open, unverified gap
metadata:
  type: project
---

`c2790003` (RC-4, `tools/graticule.py` and friends) applied all four required fixes from
`review-graticule-reader.md` plus its three optional ones, and added two things the review hadn't
asked for: an ink/blackness tiebreak in `_vote`, and `_settle_doubled_meridians`/`_meridians_at`
for the 39E doubled-meridian border. Full second-pass review:
`plans/hq-chart-layers/review-graticule-reader-2.md`. Verdict: APPROVED, no required fixes.

**Why this took real effort to clear rather than rubber-stamp**: the task brief specifically named
the two unasked-for additions as deserving the most attention. Reproduced the original review's own
failing case directly (dark decoy now resolves to the true corner, not the decoy) and swept the
doubled-meridian fix across the whole 0-14px test gap (not just the shipped test's two endpoints,
`start` in {0.0, 14.0}) -- it held at every point tried, including with a same-ink decoy placed
exactly between the two sheets' lines.

**One real, unverified gap found by reading, not reproduction**: `_meridians_at`'s cross-cell
consensus check (`all(any(... ) for xs in seen)`) is vacuously true when a doubled-meridian vertex's
`one_side` group has exactly one cell (plausible at a sheet's outer edge) -- `own` is then picked
purely by extremal position with zero cross-cell corroboration. Two attempts to turn this into an
actual misread both failed, because the tick-derived `x` this function compares against is itself
accurate enough to stay nearest the true line regardless. Logged as optional, not required, and
worth revisiting if this module is touched again near a sheet's edge.

**A near-miss worth remembering**: `report.txt`'s "meridian jog"/"parallel jog" tables showed jogs
up to ~60px at cells bordering the `p32`/`p36` seams, which looked at first like an un-fixed
parallel-axis counterpart to the meridian-doubling bug this commit fixed. It is not -- those tables
come from `chartlines.py`'s rough *survey* stage (`CrossingJog`), which is *how* those rows get
correctly marked as seams in the first place, not a report on the fine reader's own accuracy there
(whose held-out stats for the same cells are normal, 10-30m median). Before flagging a jog table
like this as a defect, check which stage produced it -- `grep` the header string in `tools/`.
