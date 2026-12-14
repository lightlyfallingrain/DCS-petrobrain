---
name: feedback_rewrite_can_silently_drop_a_proven_fix
description: When a module is rebuilt "from scratch, their code removed, not patched," check every shared primitive (pixel-score choice, tolerance, bound) it reaches for against the specific prior counterfactual that justified it last time -- a clean rewrite can silently regress a previously-found-and-fixed defect with no diff signal, because the new code never mentions the old finding at all.
metadata:
  type: feedback
---

raster-chart-viewer's `tools/graticule.py` (U20 correction 6, `plans/hq-chart-layers/plan.md`)
replaced the whole corner-reading mechanism outright ("their code is removed, not patched"). The
prior mechanism it replaced (U20 correction 4, `chartlines.read_corners`) had an explicit, dated,
previously-measured finding: raw per-channel brightness loses a colored road to the true line;
`black_score` (chroma-cancelling: `(255-max) - (max-min)`) was "confirmed load-bearing by a
counterfactual" and the plan's own text says so, twice (plan.md and a research note).

The rebuild introduced a new, cruder measure (`dark_score = 255 - max`, no chroma term) and used it
for *every* pixel read in the new module -- corner search, side-station reading, tick following.
Nothing in the new module's docstring, the plan's "U20 correction 6" section, or the diff mentions
color handling at all. The only shipped decoy test uses a *pale* color (120,170,215), which even a
chroma-blind measure separates fine (its brightness alone is far from true ink) -- so the test suite
stayed green while the specific failure mode the project had already found and fixed came back.

Reproduced directly: took the shipped pale-decoy test, swapped the color for a dark, saturated one
(120,35,15 -- a plausible dark road color, not a contrived extreme), and the corner reader locked
onto the decoy instead of the true line. Because the held-out/vote checks only validate
self-consistency among what the reader itself reads, this produces a `good` verdict with no
internal symptom -- exactly a "confident, wrong" result.

**Why this is easy to miss in review:** the rewrite's own tests pass, mypy/ruff are clean, the
measured real-chart numbers (good/needs_click counts, held-out stats) look right, and the
close-up evidence images a prior pass already rendered happen not to cross a dark-colored feature.
Nothing in the diff *says* "I stopped using the chroma-cancelling measure" -- you only find it by
grepping for the prior counterfactual's own keyword (here: `black_score`, `chroma`) across the new
module and noticing it's absent, then checking what measure took its place.

**How to apply:** when a plan or research note documents a specific counterfactual that justified a
design choice ("X wins under measure A, loses under measure B" -- any form of "we tried the naive
thing, it failed this specific way, here's the fix"), and a later stage rebuilds the code that
carried that fix, grep the new code for the same keyword. If it's gone, don't assume the choice was
reconsidered deliberately -- rebuild the counterfactual yourself (cheap: adapt the existing test,
swap the one input that mattered) before trusting the new code's own green tests. This is the same
genre as [[feedback_untested_branch_correct_but_uncovered_is_still_a_required_fix]] but one step
earlier: there the branch was never tested; here a *different* branch's own protection was tested
once, in the old code, and the new code silently stopped needing to pass it.
