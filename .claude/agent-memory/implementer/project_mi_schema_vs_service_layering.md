---
name: mi-schema-vs-service-layering
description: mission-interpreter's schema/ is the inner data layer, service/ is the outer HTTP layer -- a schema module must not import from service, even a small private helper
metadata:
  type: project
---

`mission-interpreter`'s `schema/` package (pure data-shaping, e.g. `briefing_facts.py`,
`pilot_brief_page.py`) sits below `service/` (the HTTP surface, `server.py`/`runs.py`/
`briefing_text.py`) in this subproject's layering -- `service/` imports from `schema/`, never the
reverse.

**Why it matters:** while building `schema/pilot_brief_page.build_pilot_brief_json` (MI-8 Stage 6,
`plans/mi-brief-prose/plan.md`), the natural reuse target for loadout-line rendering was
`service/briefing_text.py`'s private `_loadout_items`. Importing it from `schema/` would have
worked today (no circular import, since `briefing_text.py` doesn't import `schema.pilot_brief_page`)
but runs against the project's own layering direction. Resolved by duplicating the small (~15-line)
grouping logic locally in `pilot_brief_page.py` with a comment explaining why, rather than importing
across the boundary or inventing a third shared module for two call sites.

**How to apply:** when a `schema/` module needs something `service/` already has, check whether it's
small enough to duplicate with a one-line "why" comment before reaching for an import -- the import
would work mechanically but is the wrong direction. If the logic grows a third call site or gets
non-trivial, that's the signal to factor it into a neutral module (e.g. under `schema/` or a new
small shared package), not to import `service` from `schema`.
