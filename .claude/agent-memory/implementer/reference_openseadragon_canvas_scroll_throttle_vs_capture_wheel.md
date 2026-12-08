---
name: reference-openseadragon-canvas-scroll-throttle-vs-capture-wheel
description: OpenSeadragon 4.1.1's canvas-scroll event throttles at minScrollDeltaTime (50ms), dropping samples entirely -- a capture-phase wheel listener on a common ancestor avoids this for anything needing every raw wheel delta
metadata:
  type: reference
---

OpenSeadragon 4.1.1's internal wheel handler (the function that raises `canvas-scroll`) throttles
at `minScrollDeltaTime` (default 50ms): a wheel event arriving sooner than that after the last
*processed* one is not just un-zoomed, it never raises `canvas-scroll` at all -- the delta is
silently dropped, not merged into the next one. Verified by reading the vendored
`static/openseadragon/openseadragon.min.js` directly (grep for `minScrollDeltaTime` and the
function that reads `this._lastScrollTime`).

For a feature that needs the *raw* per-event wheel delta (e.g. panning 1:1 with a touchpad's
two-finger scroll, `raster-chart-viewer`'s RC-3 touchpad-pan fix,
`plans/rc3-chart-measuring/implementation.md`), binding to `canvas-scroll` means losing most of a
fast touchpad's events to this throttle and panning feels choppy. A capture-phase native `wheel`
listener on the chart's own common-ancestor element (matching `chart-tools.js`'s existing
capture-phase pointer-listener pattern, which that module's own comment says was verified against
the vendored OpenSeadragon source to run before any of OpenSeadragon's own trackers) sees every
event and, for the branch you intercept, `preventDefault()` + `stopPropagation()` stops
OpenSeadragon's own listener from also processing it -- the untouched branch (return early,
nothing called) falls through completely unchanged to OpenSeadragon's default handling, so the
existing zoom behaviour needs no new code at all, only its absence.

`viewport.deltaPointsFromPixels(new OpenSeadragon.Point(dx, dy))` then
`viewport.panBy(delta, true)` (immediately=true) is OpenSeadragon's own arrow-key-pan idiom
(grep the vendored source for `pixelsPerArrowPress` to find it) and is the right pixel->viewport
conversion for a manual pan from a raw screen-pixel delta; no sign flip is needed against a wheel
event's own deltaX/deltaY, since that already matches a native scrollable element's
scrollLeft/scrollTop delta convention.
