---
name: speculative-schema-written-before-consumer-needs-revisiting
description: a click/record kind added to a schema speculatively, before any real consumer exists, is worth re-checking against the real consumer's actual needs before building on it -- it may need existing tests changed, which is then a justified, reported departure, not an improvisation.
metadata:
  type: feedback
---

raster-chart-viewer's `calibration.py` had a `navaid` click kind since Stage 2.3, grouped into
`_CROSSING_CLICK_KINDS` and requiring whole-degree `lat`/`lon` fields -- written speculatively,
before the navaid gate (Stage 2.5, U15) existed to actually use it. A real navaid is almost never
on a whole-degree graticule crossing, so the schema could not carry a navaid's identity/position
at all; it had to be split into its own branch requiring `navaid_id: str` instead.

**Why this matters beyond this one case:** a schema field added "for later" with no real consumer
yet is a guess about what that consumer will need, and guesses are wrong often enough to check
before relying on them. Discovering the guess was wrong, after a real consumer exists, is not a
reason to route around it quietly -- it is a reason to fix the schema and say so.

**How to apply:** when a plan's next stage is the first real consumer of an earlier stage's
speculative field/kind, re-derive what that consumer actually needs from first principles (what
does a navaid's own identity/position look like, not what the earlier schema already assumed) before
writing code against the existing shape. If they disagree, fixing it correctly is normal
scope -- not an improvisation needing a stop-and-ask -- but it very likely touches existing tests
that pinned the old (now-wrong) shape. Report the touched tests and the reasoning in one line (what
was wrong, why the new shape is right) rather than silently working around the mismatch or leaving
both shapes to coexist. This is the project's "do not modify existing tests without explicit
permission" rule in tension with "a schema element was wrong, not merely stale" -- the latter wins
when the old tests pin the wrong thing, as long as it's reported, not improvised.
