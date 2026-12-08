---
name: mi8-ground-units-dropped-despite-approved-mock
description: MI-8 plan check — an explicitly approved mock item (own-side ground units on the route) traced to no stage, field, or deferral anywhere in a plan whose own "Prior work check" claimed the underlying data already existed
metadata:
  type: project
---

MI-8 (pilot-brief LAN page) plan.md traced cleanly for 13 of 14 expectations, but E10 ("own-side
ground units on our route appear, e.g. BTR-82A group PAN beside WP1, MGRS" — user approved this in
Mock 3, *"this is good addition"*) had no stage, no new field, and no Risks/deferral mention
anywhere in the plan.

**Why it slipped through on a first skim:** the plan's own "Prior work check" asserted "this plan's
job is almost entirely to render and filter data MI-7 already produces" — a true claim for most of
the plan's content, but not for this one item: MI-7's `briefing_facts.py` has no ground-unit field
at all (verified directly by reading the file at the plan's own commit, not trusting the claim).
**How caught:** `grep`ed the plan text for the concrete nouns from the expectation ("ground unit",
"PAN", "BTR") — zero hits — then verified the predecessor module really lacks the field, rather than
assuming a Prior-work-check summary about "already produces" covers every item it's adjacent to.

**General lesson:** an architect's summary claim that "the hard data already exists, this plan just
renders it" is a claim about *most* of the plan, not a license to skip grepping each individual E<n>
against the actual affected-modules/stage list. Grep the plan for the expectation's own concrete
nouns (not just its ID) before marking it met on the strength of a prior-work summary.

Also noted in the same pass, lower severity: `plan.md` cited "mock 9" three times for a layout
decision that `explore-notes.md` only records as "Mock 6" — no mock 9 exists in the file. No
behavioural consequence (Mock 6's content matches what was built), but see
[[feedback_briefs_quote_the_plan]] for why citation drift between a brief's wording and the record
is worth flagging even when harmless this time.

See also [[project_mi7_territory_caption_only_and_diagram_mismatch]] and
[[project_mi7_u5_geometry_resolves_findings_legend_none_fork]] for the rest of this MI-7/MI-8
lineage's plan-check history.
