---
name: feedback_approval_quote_can_predate_the_feature_it_gets_cited_for
description: When a dispatch says "the user approved it" but no file holds that approval, ask the main loop to record it rather than concluding it never happened; an older quote that merely says "approved" may be about the previous stage
metadata:
  type: feedback
---

On `rc3-chart-measuring`'s snap-to-ruler-edge stage (2026-12-09) the DoD dispatch said the user had
live-tested and approved the stage. The only "approved" quote on file was the earlier *"ruler
approved ... then drawing a line with the ruler"*, which is about the ruler. DoD concluded the snap
approval was a misattribution and reported acceptance PENDING.

**That conclusion was wrong.** The user had tested the snap build in their browser and replied
*"approved"* in the conversation; the main loop had not yet written that reply to any file. The
twelve-minute span between commits did not rule out a test: the user tests while the review agents
run.

**Lesson, both halves:**
- An older quote that says "approved" may be about the previous stage. Checking its wording
  against what was built is right.
- But a missing quote means "not recorded yet", not "did not happen". Report it as
  "approval asserted by the dispatch, not on file", and name the file it should be in, rather than
  stating the user never tested it.

The main loop's half: write the user's acceptance words into the stage's spec or acceptance doc
before dispatching DoD (now done for this stage, in `snap-spec.md`, "Live acceptance").
