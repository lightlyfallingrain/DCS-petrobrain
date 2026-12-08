---
name: reference_openseadragon_contextmenu_no_default_preventdefault
description: OpenSeadragon 4.1.1's own contextmenu handling never calls preventDefault/stopPropagation unless a contextMenuHandler option is configured, so a plain bubble-phase "contextmenu" listener on an ancestor of #viewer is enough to suppress the native menu -- no capture-phase intercept needed, unlike pointer/wheel events.
metadata:
  type: reference
---

Found while building RC-3's U25 ("mouse right click selects hand tool", plus suppressing the
browser's native context menu over the chart) on `raster-chart-viewer/static/index.html`.

Read the vendored `static/openseadragon/openseadragon.min.js` (4.1.1) directly rather than
assuming: its `contextmenu` tracker handler only calls the event's own `contextMenuHandler(i)` (a
user-supplied option nobody here configures) and otherwise never touches `preventDefault`/
`stopPropagation` on the native event. So a native `contextmenu` DOM event fired on `#viewer`'s own
canvas bubbles untouched all the way up to any ancestor's own bubble-phase listener.

**Practical consequence: a single listener on a shared ancestor (`#chart-area`), bubble phase (not
capture), calling `e.preventDefault()`, is sufficient** to suppress the native menu everywhere in
the chart area -- no `gestureSettings*` sweep, no capture-phase intercept, unlike pointer-down/
wheel handling (`[[reference_openseadragon_sibling_dom_overlay_isolation]]`), which does need
capture-phase ordering because OpenSeadragon's own trackers actively consume those events deeper
in the tree. `contextmenu` is the one native event type this vendored build leaves entirely alone
by default.

Still needed alongside it: a guard in `chart-tools.js`'s own capture-phase `pointerdown` handler
(and `drawing.js`'s `onPress`) to ignore a non-primary mouse button (`e.button !== 0`), so a
right-click never first grabs a tool or places a mark before the `contextmenu` event even fires.
