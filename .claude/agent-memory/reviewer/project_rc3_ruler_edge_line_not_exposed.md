---
name: project_rc3_ruler_edge_line_not_exposed
description: RC-3 stage 1 (the ruler) plan explicitly said "the ruler's code should expose its edge line so [marker-snap] needs nothing more from it", but ruler.js's controller returns only {onTierOpened} -- center/angleDeg/lengthPx are private closure state with no accessor. Required fix at review.
metadata:
  type: project
---

`plans/rc3-chart-measuring/plan.md`'s "Out of scope" section, under "Snapping the marker to the
ruler's edge" (a deferred feature, correctly not built in this stage), states as a requirement on
*this* stage's code: *"The ruler's code should expose its edge line so this needs nothing more
from it."* `raster-chart-viewer/static/ruler.js`'s `createController` returns only
`{onTierOpened}` — `center`, `angleDeg`, `lengthPx` and `RULER_WIDTH_PX` live purely inside the
closure, with no getter. `implementation.md` never mentions this line at all — not built, not
disclosed as deliberately deferred.

**Why this is worth remembering:** this is the exact shape the project's "every accepted plan
decision is present — built, or deferred to a named stage" check exists for (root `CLAUDE.md`,
reviewer.md's own ledger section) — except the line lived in a plan's "Out of scope" prose, not
under a `**U<n>` id, so `accepted-items-ledger.sh` could never have caught it even with a matching
heading (it only tracks numbered decisions). A plan's "Out of scope" section can still carry a
present-tense requirement on the current stage's code ("expose X now, so stage N+1 needs nothing
more") distinct from the deferred feature itself. Read that section for sentences in the present
tense, not just the list of what's deferred.

**How to apply:** when a plan's "Out of scope"/deferred-feature section includes a forward-looking
requirement on the current stage ("code should expose/support X so the next stage needs nothing
more"), check it exists in the diff the same way a `U<n>` item would be checked — it won't be
caught by the ledger script, and it's easy to read past since it's phrased as scaffolding for a
feature that is itself correctly out of scope.

See [[feedback_accepted_items_ledger_misses_non_canonical_heading_phrase]] (dod memory) for the
unrelated but adjacent finding on this same plan family — the ledger script's heading-anchor miss.
