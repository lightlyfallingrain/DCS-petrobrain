---
name: bl-b154-amendment11-part1-disclosure-gap
description: BL-B154 amendment 11 (link-lost hand-back) — rule itself correctly scoped against U71/U73, but its changelog row names "new 1.21" not "Part 1," so the pilot-facing section was never told
metadata:
  type: project
---

BL-B154 (one flight law), amendment 11, 2026-12-08: a direct build of the user's own sentence ("if
connection to body layer is lost for more than ~5 s, hand back immediately"), skipping goal-aligner since
it came straight from the user's words. The mechanism (D11-1, new 1.21) traced cleanly against U71/U73
("the four attitude hand-backs") — it is explicitly scoped as a separate thing ("not part of the four
attitude hand-backs; it is the take's own precondition held for the whole take"), model time respected,
nil-lease counted as lost, bounds sane (2–30 s around a 5 s default).

**The gap:** every other amendment's changelog table marks its destination "Part 1" when it changes what
the pilot notices (e.g. amendment 2a's "Diagrams approved … | Part 1; appendix note |"). Amendment 11's
row said "new 1.21" only — the technical section. Grep for "Amendment 11" across the whole plan found
exactly two hits: the changelog row and the 1.21 section itself. Nothing was added to Part 1's "What you
will notice" / "What you must do" prose, so a pilot reading only the plan's own pilot-facing contract would
not learn that a silent, unannounced hand-back (the spoken line is lost with the link) can now happen
mid-flight on a dropped LAN connection.

**Why:** the pattern of checking a changelog row's own "Where" column against the project's established
convention (what gets a "Part 1" destination vs. what doesn't) is a cheap, mechanical way to catch a
disclosure gap that a narrower trace against U71/U73 alone would miss — the rule can be behaviourally
correct and still never reach the one document the project uses to tell the pilot what changed.

**How to apply:** when a plan's changelog table has a "Where" column, check whether a user-visible
behaviour change's row points at Part 1 — if it only points at a numbered technical section, that's a
finding even when the mechanism itself is sound. Compare against [[project_bl16_takeover_correction_transient_undisclosed]]
(a different shape: a disclosed mitigation's own residual left unstated) — here the mechanism's existence
itself, not a residual, is what's undisclosed.
