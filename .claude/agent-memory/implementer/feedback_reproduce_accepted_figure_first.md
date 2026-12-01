---
name: reproduce-accepted-figure-first
description: Before bounding a test against a user-accepted number (e.g. U50's 67.5 m), reproduce that number on the current tip with the feature OFF; prototype figures go stale when later items integrate
metadata:
  type: feedback
---

When a brief says "report X against the figure the user accepted, stop if it exceeds by > N",
first run the accepted scenario on the current tip with the new change OFF.

**Why:** BL-16 s14 terrain-trigger amendment (2026-12-01). U50's accepted "67.5 m after a break
near a 50 m floor" came from a design-stage prototype before items 1/2 were integrated. On the tip,
with the clause off, the 180° break from 120 m already ended at 75–82 m. Without that baseline,
the stop condition would have been blamed on the new clause alone. The prototype's driver was
also not on disk, so the exact shape could not be recovered.

**How to apply:** report three columns, accepted / tip-off / tip-on. The decision then separates
"the new change costs this much" from "the accepted number was already stale". In a toy-plant
sweep, also trace one worst case step by step. Here the overshoot was three accepted mechanisms
stacking (the new trigger binds inside the break, the break hold, the goal re-pin at the break's
end), and no aggregate table showed that. See [[sweep-before-bounding]] if one exists.
