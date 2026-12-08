---
name: reference_openseadragon_sibling_dom_overlay_isolation
description: A real DOM element that is a sibling of OpenSeadragon's own #viewer (not a descendant) never reaches any OpenSeadragon listener for events targeting it -- verified against the vendored 4.1.1 source including its window.top pointerup fallback -- so a screen-fixed widget (ruler, protractor, any future chart tool) needs no gestureSettings suppression for its own first pointer; only a second pointer landing elsewhere still needs an explicit capture-phase intercept.
metadata:
  type: reference
---

Found/confirmed while building RC-3 stage 1's `raster-chart-viewer/static/ruler.js` (a screen-fixed
measuring ruler drawn over the OpenSeadragon viewer), by reading the vendored, minified
`static/openseadragon/openseadragon.min.js` (4.1.1) directly, extending
[[reference_openseadragon_canvas_drag_events_and_pointer_gating]].

**The decisive design choice: make the overlay a real DOM element that is a *sibling* of `#viewer`
(e.g. both children of a shared wrapper), not a descendant of it, and bind the overlay's own
pointer/wheel listeners directly to that element.** OpenSeadragon's `MouseTracker` subscribes its
real handlers (`pointerdown`, `wheel`, `click`, etc. -- `MouseTracker.subscribeEvents`) via a
generic `getElement(e).addEventListener(...)` bound to the *specific* element each tracker was
constructed with (`this.canvas`/`this.container`, both descendants of `#viewer`). A native event
whose `target` is a sibling subtree's element is dispatched only along *that* subtree's own
ancestor chain -- it never reaches a listener bound to an unrelated element, capture or bubble,
with no `stopPropagation` needed. This means: a drag, click, wheel-scroll or multi-finger gesture
that starts on the overlay structurally cannot pan/zoom/flick/click-zoom the chart -- there is
nothing to suppress for the overlay's *own* first pointer, unlike `drawing.js` (RC-2), which draws
through OpenSeadragon's own `canvas-press`/`-drag` events on the *same* canvas and therefore needs
explicit `gestureSettings*` suppression (clickToZoom/flickEnabled/dblClickToZoom) for every mode it
runs in.

**Checked specifically, since "it's a different subtree" is a structural claim worth verifying
rather than assuming: does OpenSeadragon bind *any* handler at `document`/`window` level that would
bypass this isolation?** Searched for `window`/`document`-scoped `addEventListener` calls. Found
exactly one real (non-feature-detection) case: `c.addEvent(window.top, i.upName, i.upHandler, !0)`
(capture phase) -- a **legacy fallback** for browsers without native `setPointerCapture`, used to
keep tracking a release that happens outside the pressed element's bounds. Traced its call site: it
is invoked *only* from inside the function that handles a `pointerdown` that already reached the
tracker's own bound element (`b(e,t)` in the minified source, called from the generic
`getElement(e).addEventListener("pointerdown", b)` registration) -- so it is never armed for a
pointer whose `pointerdown` never reached OpenSeadragon in the first place. Modern browsers instead
call `e.element.setPointerCapture(t.id)` directly (no document/window listener at all). Either way,
**a pointerdown that never reaches OpenSeadragon's own tracked element never arms either
mechanism** -- the sibling-subtree isolation holds all the way through release, not just press.

**The one case that still needs an explicit intercept: a *second* pointer landing inside `#viewer`
itself while the overlay already holds the first one** (e.g. "two-finger twist, second finger
anywhere" on a ruler). That pointerdown *would* reach OpenSeadragon's tracked element unless
stopped. The fix is the same capture-phase-on-a-common-ancestor technique
[[reference_openseadragon_canvas_drag_events_and_pointer_gating]] already established for RC-2's
multitouch-cancel fix, just one level higher: bind the capture-phase `pointerdown`/`pointermove`/
`pointerup`/`pointercancel` listeners to the element that is the common ancestor of *both* the
overlay and `#viewer`'s own descendants (not `viewerElement`/`#viewer` itself, which is not an
ancestor of a sibling overlay), and call `preventDefault()`/`stopPropagation()` on the second
pointer's events for as long as the gesture holds it -- this runs structurally before OpenSeadragon's
own listener on the deeper canvas/container element, by DOM capture-phase ordering, not by timing.

**Practical implication for the next chart tool built this way (dividers, compass rose, RC-B3's
look pass):** no `gestureSettings*` sweep is needed for the tool's own first-pointer interactions at
all, only for any gesture that can legitimately involve a second pointer landing outside the tool's
own element.

**2026-12-08, same session, after U17 ("all tools on the glass together"):** the capture-phase
listeners described above moved out of `ruler.js` into a new shared `static/glass-tools.js`
(`createManager`), bound once on `#chart-area` for every registered tool rather than once per
tool -- the isolation argument itself is unchanged (it is about the DOM subtree boundary, not
about which module owns the listener), but a reader should no longer look for
`onPointerDownCapture` inside `ruler.js`.
