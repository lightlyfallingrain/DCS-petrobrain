---
name: rc3-eraser-shift-effectivemode-vs-ismarkeractive-split
description: raster-chart-viewer drawing.js -- isMarkerActive()/selectedMarkerColor() deliberately ignore Shift (use raw state.mode) while the pointer-driven stroke path uses effectiveMode() (Shift-aware); this is intentional per eraser-spec.md E6, not a bug to flag
metadata:
  type: project
---

`raster-chart-viewer/static/drawing.js` (RC-3 eraser, `feature/rc3-eraser`, merged via
`plans/rc3-chart-measuring/eraser-spec.md` E6): Shift held with a pen selected makes a plain
click/drag on the chart erase instead of draw (`effectiveMode()`, read in `onPress`/
`onHoverMove`/`drawEraserOutline`/`setButtonStates`). But `isMarkerActive()` and
`selectedMarkerColor()` -- the two narrow queries `harppi.js` and `chart-tools.js` read to decide
whether the harppi's own pen-arm drag draws, and in what colour -- are keyed on raw
`isAllowedColor(state.mode)`, **not** `effectiveMode()`. So a Shift+drag directly on the harppi's
pen-arm still draws normally in the selected colour; only a plain press on open chart erases.

**Why, so this isn't misread as a bug next time:** the user's own words in E6 carve this out
explicitly -- "the harppi pen still draws with Shift (H20: no shift behaviour change)" --
confirmed live-tested and approved (`eraser-spec.md` "Approval"). `beginExternalStroke`'s guard
(`isAllowedColor(state.mode)`, never `effectiveMode()`) is also what guarantees a harppi-driven
stroke can never silently become an eraser stroke -- a second, load-bearing reason for the split,
not just the H20 carve-out.

**One residual cosmetic artifact of the split** (noted optional in `review-eraser.md`, not a
required fix): the dashed eraser-size outline (E5) is driven by `effectiveMode()`, so it shows
while Shift-dragging the harppi's pen-arm even though that drag draws normally in that case. Low
value to chase since it's cosmetic only and the user already approved the underlying behaviour.

**How to apply:** when reviewing a future `drawing.js`/`harppi.js` change that touches Shift,
`effectiveMode()`, `isMarkerActive()`, or `selectedMarkerColor()`, check which of the two
("would a stroke started here get the wrong colour/mode" vs "would harppi's own grab-drag draw")
the change is meant to affect before treating a raw-vs-effective mismatch as a defect.
