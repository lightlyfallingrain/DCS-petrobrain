---
name: mi7-real-mission-counts
description: Flaming Aleppo M04 and Mi-8 Rescue Angels real unit/group/drawing-object counts, measured for MI-7's performance review — use instead of re-guessing mission scale for mission-interpreter work.
metadata:
  type: project
---

Measured directly (not reasoned) against the two real sample missions used for mission-interpreter
performance reviews (`win-mac-sync/from-windows/t/`, read-only, third-party, never committed),
2026-12-07, MI-7 Stages 1-7 review:

- **Flaming Aleppo M04** (37 MB `.miz`): 398 groups, **522 units** (prompt's own "~450 units"
  estimate was close but not exact — use the measured figure), 34 drawing objects across 5 layers.
  `read_miz` parse: ~495 ms. RSS delta while parsing: ~12 MB (not a multiple of file size).
- **Mi-8 Rescue Angels** (3.9 MB `.miz`): 60 groups, 129 units, 0 drawing objects.

In-memory, no-I/O stages (`filter.type_prior.derive_type_priors`, `filter.crew_available`,
`schema.territory.extract_territory`/`candidate_legend_colours`) all measured **under 5 ms** even
at Flaming Aleppo's scale — a full walk of every unit/group/drawing-object in a real mission is not
a credible risk in this subproject; the dominant costs are always `read_miz`'s own parse
(~500 ms) and the model/world-model HTTP calls (see [[mi-b3-world-enrich-per-item]], not yet
written as its own memory — see `mission-interpreter/ROADMAP/MI-B3.md`).

**Lesson for next review**: measure against these two files directly rather than reasoning from
the prompt's stated counts — "~450 units" and the measured 522 differ by ~16%, cheap to close with
one script run (`.claude/scripts/memory-search.py` "measure n before scaling" memory applies here
too, one directory up).
