---
name: bl-b154-amendment13-speed-bound-clean
description: BL-B154 amendment 13 (280 km/h speed bound) traced cleanly against OL15; found a new voice line silently inheriting an existing link-loss disclosure instead of restating it
metadata:
  type: project
---

Amendment 13 (1.23, Stage 6) built one function (`M.speed_goal_bounded`) read by every writer/reader of the
stored speed goal, closing OL15's own "not built" gap (an unspoken take was uncapped). Traced cleanly: met,
not narrowed, not contradicted — the plan proves the bound algebraically against amendment 12a's 135 km/h
floor/lift (different field, non-overlapping ranges) rather than just asserting it, and tests it (ce).

**Why:** when a new mechanism adds behaviour that reuses an *already-disclosed* limitation of an earlier
amendment (here: amendment 11's "the urgent line can't be heard with the link down, said here so nobody
expects to hear it"), the new mechanism's own text can go quiet about inheriting that same limitation — D13-3
adds a second voice line gated on body-layer telemetry but never mentions the link at all. Not a behavioural
defect (nothing acts on it, OL18/"nothing new to hear" isn't violated), but it is the shape the whole-plan
check exists to catch: a disclosure that lived next to one mechanism doesn't automatically travel to a sibling
mechanism added later, even when both depend on the same channel.

**How to apply:** when a plan amendment adds a new output (a line, a callout, a trace field) that depends on a
channel/precondition an **earlier** amendment already named and disclosed a failure mode for (a link, a lease,
a stale reading), grep whether the new output's own section repeats that disclosure. If it doesn't, it's a
one-line Finding, not a blocker — note it and move on rather than inflating the verdict.
