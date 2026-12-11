---
name: feedback_validate_derived_fields_against_direct_measurement
description: Before trusting a derived correction/offset field as ground truth for a fit or a check, validate it against a direct measurement in the same units it claims to explain -- a synthetic test with zero jog can hide the field's own baked-in bias indefinitely (RC-4 Stage 2.4b/U20)
type: feedback
---

On RC-4 Stage 2.4b (raster-chart-viewer per-cell paper-chart fit), a per-cell Coons patch was built
by fitting a low-order curve to an *offset field* — `measured_px - base_model.latlon_to_px(lat,
lon)` — rather than to the raw measured pixels. Every synthetic test passed, including ones
purpose-built to break the mechanism. The real-data run held out at 481 m median (worse than the
per-sheet affine it replaced), with no synthetic coverage pointing at why.

**Why the tests could not have caught it.** Every synthetic fixture built its "ground truth" with
`model_w = _model()`, identical in every parameter to the `base_model` the fit subtracted. The
offset field was therefore *exactly zero* everywhere in every test with no deliberate jog — a
degree-0 constant curve, trivially exact regardless of how curved the real base-model projection
actually was. The field's own bias (the base model's flat-affine-on-tmerc projection diverging
from a real chart's own, different, apparently Lambert-conic projection) was structurally
invisible to a test suite that never varied the base model independently of the "truth" it was
checked against.

**What found it, and the general technique.** Main loop supplied (and the agent independently
reproduced) a *direct* measurement in pixel space: worst-sample deviation from each measured
segment's own straight chord, with and without one least-squares bow term, computed straight from
the raw traces — no projection model, no offset, nothing derived. That showed the real paper
itself bows at most ~8.6 px. A second diagnostic then computed the *same* bow-residual measure on
the offset field itself, per real edge, and found up to ~41 px *within a single edge's own fit* —
i.e. the offset field disagreed with its own claimed smoothness by 5x more than the paper's own
measured curvature. That gap is what proved the offset field, not the paper, was the thing with
485 m of held-out error in it.

**The rule, generalised:** when a fit or a check is built on a *derived* field (an offset, a
residual, a normalized ratio — anything computed by subtracting or dividing by a model rather than
measured directly), and that field's own correctness is never independently checked against a
direct measurement in its own units, trust it only as far as the model it was derived from.
Specifically:
- A synthetic test where the "ground truth" generator and the "model being corrected" are the same
  object (zero jog, zero error, zero everything) proves the *formula* is wired correctly, never
  that the *field* behaves sanely when the two diverge, which is the only case that matters in
  production.
- If a real-data run shows a large unexplained error on a derived-field check, the first move
  before tuning thresholds is to measure the field itself directly, in its own units, against
  whatever it claims to approximate — here, pixel-space bow vs. the chord, computed two ways (raw
  trace, and the field under test) and compared.
- The fix, once found, was not a bigger/different offset model — it was dropping the offset field
  entirely and fitting the measured pixels directly, keeping the model that had been the source of
  bias only as a position-*independent* bootstrap (ordering samples along an edge), never as a
  correction being applied. "Keep the model for what it's still safe for, drop it for what it
  isn't" is the shape of the fix whenever this pattern recurs.

See `feedback_stop_and_report_oversized_merged_units`'s "Stage 2.4b continuation" for this
feature's full timeline, and `plans/hq-chart-layers/implementation.md`'s "Stage 2.4b correction"
section for the measurement numbers and the redesign.
