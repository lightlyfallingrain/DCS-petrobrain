---
name: feedback_rough_affine_seed_relative_not_absolute
description: When seeding a local pixel search from a crude/rough global affine over a large mosaic, anchor relative to a nearby already-measured point and use only the affine's linear part — never its absolute translation, which drifts with distance from its own fit points
metadata:
  type: feedback
---

While building `fit_chart.py local-gate` (hq-chart-layers Stage 2c gate run 2, U8 grid-square
method, 2026-12-10): seeding a navaid's containing UTM square's corner search windows from a crude
7-point graticule affine's raw prediction (`apply_affine(rough_affine, corner_xz)`) missed the true
corner outright for the very first navaid tried (ALEPPO) — the search window was nowhere near the
real crossing.

**Why:** the rough affine's own residual at its own 7 fit points is 310-2340 m (measured directly,
not assumed) — this project's Syria chart spans ~1000km and a single affine cannot track real
`tmerc` curvature over that range (gate run 1's own finding), so its *absolute translation* error
grows with distance from whichever points it was fit from.

**The fix:** predict each corner's pixel *relative to the navaid's own already-measured pixel*,
through only the affine's **linear** (scale/rotation) part — `predicted = navaid_px + (a*dx +
b*dz, d*dx + e*dz)` where `dx, dz` is the corner's offset from the navaid in DCS x/z, never
`predicted = navaid_px + (affine's absolute c, f translation applied to the corner's own absolute
xz)`. This worked: 11 of 13 navaids landed within a 150px search window afterward, because a
corner is always within 10km of its own navaid, and the affine's scale/rotation stays locally
reliable (confirmed: the rough affine's rotation terms were tiny, ~1e-4) even where its absolute
translation has drifted kilometres from reality.

**How to apply:** any time a crude/global model is used only to *seed a local search window* near a
point whose own position is already independently known, anchor the prediction on that known point
and apply only the model's local (linear) behaviour to the small offset — never apply the model's
full absolute output to the far-away target directly. This is a narrower, cheaper fix than refitting
a better global model, and is the right tool specifically for "I need a rough pixel guess within a
few hundred pixels of a point I already know approximately," not for an actual fit.
