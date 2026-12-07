---
name: mi7-u5-geometry-resolves-findings-legend-none-fork
description: MI-7 second amendment (U5, territory carries drawing geometry) cleanly resolved both first-pass findings; surfaced a new, undecided fork in E7's own wording rather than a contradiction
metadata:
  type: project
---

MI-7 (`plans/mi-briefing-reading/`), second-pass check, 2026-12-07. Verdict ALIGNED.

U5 ("carry the shapes, they are necessary") replaced the flat caption tuple with real outline
geometry (`FilledArea`/`TerritoryLine`/`Territory`, DCS map coordinates, byte-confirmed against a
real `.miz`) and fixed both prior findings in one amendment:

1. Finding 1 (both design diagrams routed the legend answer into the pilot's brief, contradicting
   Stage 6's own text) — fixed by the same amendment round, both diagrams redrawn to feed
   Petrovich's data only (`PDATA`/`OUT`), and the plan says so explicitly ("Finding 1's fix below
   keeps that boundary") — worth checking a diagram fix is *stated* as deliberate, not just visually
   different, since a silent redraw could mean "forgot to update" as easily as "fixed".
2. Finding 2 (captions with no geometry couldn't satisfy E7) — fixed directly by the geometry.

**New, non-blocking fork found while re-tracing E7**: E7's own wording is "no legend → no
territory, not an invented one." The amendment's join logic instead keeps the geometry and sets
`legend: None` — "no invented *label*," not "no area at all." Defensible (ships geometry now,
consumed later — same posture as `type_prior`/`friendly_flights`), but it is a real fork in what E7
could mean, not yet closed by the user, and genuinely undocumented (`gq.sh` found no indexed
consumer; `memory-search.py` found nothing). Logged as a Finding + a question for a future
consumer's own plan, not a verdict-changing contradiction — there is no `belief/` consumer yet to
act on either reading.

**Whole-plan check** (2+ amendments, AGENTS.md trigger): this plan has no aircraft-control surface,
so the BL-16 "two amendments, each sound alone, together an upset" shape (shared state / cap
removed / priority changed) had no analogous mechanism to check — a data-schema plan's amendments
can still be walked through the same table, they just come back clean. Don't skip the whole-plan
check just because the domain looks safe; the table is cheap and says so explicitly instead of
assuming it.

See [[project_mi7_territory_caption_only_and_diagram_mismatch]] for the first-pass findings this
resolves.
