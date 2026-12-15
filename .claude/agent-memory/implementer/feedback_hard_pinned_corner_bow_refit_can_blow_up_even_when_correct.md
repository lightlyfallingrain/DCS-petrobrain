---
name: feedback_hard_pinned_corner_bow_refit_can_blow_up_even_when_correct
description: replacing a cell's own chord endpoint with an independently measured, more accurate corner and then refitting a single-scalar bow against that corner from unchanged real samples can increase the bow 6-13x even when nothing is wrong with the corner -- the held-out check gets stricter, not the fit worse
metadata:
  type: feedback
---

U20 correction 4 (`plans/hq-chart-layers/plan.md`/`implementation.md`, 2026-12-14) replaced each
cell's own chord-intersection corner (U20 correction 2) with a directly-read, cross-cell-voted
position wherever one was available, per the orchestrator's own design: "each side is the chord
between its given corners, with bow fit only from real trace samples lying on that line." This is
a **hard pin** (the override replaces the corner outright) feeding a **separate** bow refit
(`_fit_bow(corners[a], corners[b], samples[side])`, against real samples only).

Measured on a random, unbiased 20-cell sample of the real Syria 32m survey (not cherry-picked
problem cells): the new mechanism's bow terms came out **median 651m, max 5734m**, against the
*same* real samples and the *old* mechanism's own **median 109m, max 448m** on the identical
cells. The corner positions themselves barely moved (2-16px on one directly-compared cell) — the
bow blew up anyway. Mechanism: `_fit_bow` projects each real sample onto the (possibly slightly
rotated) new chord via `_chord_param` and fits one scalar `bow*t*(1-t)` term to the resulting
`(t, perp)` pairs by least squares. If the samples' own real perp-vs-t trend is closer to *linear*
than *parabolic* (common when the chord's angle shifts even slightly, or the samples cover only
part of the side's own t-range), the best-fit parabola coefficient has to be large to explain the
far-end behaviour the linear trend implies, even though nothing about the corner itself is wrong —
the model (not the measurement) is what cannot represent the shift gracefully.

**Consequence**: a per-cell held-out check (`fit_cells`'s own "predict a side from the other
three") that was calibrated against the old, loosely-nudged corner reads *worse*, sometimes much
worse, once the corner is genuinely pinned — even on cells whose corner is now demonstrably more
accurate (confirmed independently: 99 of 102 interior crossings resolve cleanly, and the
downstream navaid gate's own median *improved*, 663m -> 525m). Chart-wide `good`-cell count
collapsing (88 -> 16 here) is not, by itself, evidence the correction is wrong.

**How to apply**: before concluding a hard-pin-then-refit change is a regression (or a win) from
verdict/held-out counts alone, isolate the *positions* from the *downstream fit numbers* on a few
concrete cells, and check an independent, unrelated accuracy signal (here, navaid-gate) rather than
trusting the same held-out mechanism that the change just made stricter. Do not loosen the
held-out bars to make counts look better (`CLAUDE.md` "Never loosen the U20 bars") — report the
verdict-model/bow-model tension as an open architectural question instead of quietly shipping
either a watered-down bar or a known-insane bow. Do not unilaterally soften a hard-pin design
("nudge" instead of "replace") to chase a better good-count without the user/architect signing off
— that is exactly the kind of departure `CLAUDE.md`'s "Do not reinvent the wheel" section requires
naming explicitly, not improvising mid-implementation.
