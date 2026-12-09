---
name: feedback_approval_quote_can_predate_the_feature_it_gets_cited_for
description: A "the user approved it" quote on record can be about the stage that came before, carried forward by a later role's header into citing it for a feature the user never saw tested -- check the quote's own timestamp/wording against what was actually built when it was said
metadata:
  type: feedback
---

On `rc3-chart-measuring`'s snap-to-ruler-edge stage (2026-12-09), the DoD dispatch stated "the user
live-tested and approved it." The only "approved" quote on file
(`plans/rc3-chart-measuring/snap-spec.md`: *"ruler approved. perf, sec, merge. then drawing a line
with the ruler."*) is about the **ruler** — said as the instruction to build the snap feature
*next*, before it existed. `review-snap.md`'s own header repeated the same claim for the snap
stage, which is almost certainly the same misattribution copied forward rather than a second,
independent observation: the full build→review→perf→security sequence for the snap stage spans
twelve minutes by commit timestamp, not enough time for an interleaved live browser session.

**Why this happens:** a plan/spec file quotes the user's own words once, at the moment they said
"yes, now build the next thing." Every later role reads that quote and, because it is the only
quote on file and it says "approved," cites it as approval *of the thing just built* rather than
*of the thing that came before*. Nothing forces a check of what had actually been built when the
quote was said.

**How to apply:** when a dispatch or an earlier role's report asserts "the user tested/approved
this," find the actual quote, then check two things: (1) does its wording name the specific
behaviour just built, not a predecessor stage or a general go-ahead; (2) does its timestamp (or the
commit timestamps bracketing it) leave room for a real live session, not minutes. If either check
fails, do not pass the claim through — report acceptance as PENDING (live) instead, per root
CLAUDE.md's "never block a merge on live acceptance" rule; this does not block anything, it just
keeps the record honest. See also this role's own prior "state the tip sha" and "inputs arrive as
unverified prose" lessons — this is the same discipline applied to an acceptance claim rather than
a status/sha claim.
