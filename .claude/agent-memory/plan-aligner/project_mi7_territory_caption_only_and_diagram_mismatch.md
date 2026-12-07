---
name: mi7-territory-caption-only-and-diagram-mismatch
description: MI-7 briefing-reading plan check — legend-question data is captions with no geometry, and both design diagrams contradict the stage text that says it's never rendered to the pilot
metadata:
  type: project
---

MI-7 (mission-interpreter briefing rework, `plans/mi-briefing-reading/`), amended once (U1–U4),
checked CONCERNS, 2026-12-07.

Two findings, same root cause (a plan's own text being more careful than its diagram/data-shape):

1. **Both Design Overview diagrams** (data-flow and who-owns-what) draw the map-legend console
   answer flowing into the pilot's printed brief (`LEGQ -. pilot's answer .-> BRIEF` /
   `QUEST --> RENDER`). Stage 6's prose is explicit and reasoned that it goes **only** to
   Petrovich's data, never the pilot's brief ("not so the pilot is told their own map back").
   Both diagrams agreeing with each other against the text is a stronger signal than one slip —
   check diagrams against the stage text that governs the same mechanism, not just against each
   other.
2. **`territory_legend: tuple[Tagged[str], ...]`** is a flat list of free-text answers with no
   colour/geometry key attached. `mission.drawings` is confirmed (grep) never modeled as a
   dataclass anywhere in `miz/tree.py` — it stays in the raw passthrough dict — and this plan
   doesn't add one. So "Petrovich holds labelled territory" (the goal check's E7) isn't actually
   delivered: there's no area, just captions. The plan's own "how far Petrovich's data travels"
   section treats this as finished/schema-complete, the same posture it correctly uses for
   `type_prior` (data exists, consumption deferred) — but here the *data itself*, not just its
   consumption, is incomplete. Worth distinguishing those two shapes: "shipped but unconsumed" vs.
   "shipped incomplete and called finished."

See [[project_bl16_lv3_diagram_not_redrawn_after_correction]] for the general pattern (diagram
review reaches prose but not the mermaid) — this is the same shape on a first-pass plan rather
than a correction round, so it's not that the diagram wasn't *updated*, it may never have matched
the text in the first place.
