---
name: reference_openseadragon_canvas_drag_events_and_pointer_gating
description: OpenSeadragon 4.1.1's canvas-press/-drag/-release event API -- which carry preventDefaultAction, that MouseTracker already gates canvas-drag to a single active pointer (so two-finger touch never reaches it), and that gestureSettingsMouse/Touch are live mutable objects, not snapshots.
metadata:
  type: reference
---

Found/confirmed while building RC-2's `raster-chart-viewer/static/drawing.js` (freehand drawing
over the OpenSeadragon viewer), by reading the vendored, minified
`static/openseadragon/openseadragon.min.js` (4.1.1) directly rather than guessing from the docs
site, since this project vendors minified-only.

**Only `canvas-drag` (of press/drag/release) carries `preventDefaultAction`.** `canvas-press` and
`canvas-release` raise with no such field — there is nothing to cancel on those two, because press
alone never pans and release never re-triggers panning either. Setting
`event.preventDefaultAction = true` inside a `canvas-drag` handler is the only hook point for
"stop OpenSeadragon's own drag-to-pan while I handle this drag myself." (`canvas-click`,
`canvas-double-click`, `canvas-key` and the pinch/zoom handlers also carry it; press/release do
not.)

**OpenSeadragon's own `MouseTracker` already gates `dragHandler` to a single active pointer.** The
call site reads `else if(1===s.contacts){ ...; n.dragHandler(...) }`, with a sibling branch calling
`pinchHandler` instead, gated on `"touch"===r.type` with two `pinchGPoints`. **A two-finger touch
drag therefore never reaches `canvas-drag` at all** — it routes to `canvas-pinch` instead. Anyone
building a draw-vs-pan distinction for a canvas overlay does not need to count active pointers
themselves to keep a two-finger gesture from being treated as a one-finger drag; OpenSeadragon has
already made that split before `canvas-drag` ever fires.

**`viewer.gestureSettingsMouse` / `gestureSettingsTouch` / `gestureSettingsPen` are live, directly
mutable objects**, not a snapshot copied at construction — `gestureSettingsByDeviceType(type)`
`return`s the stored object itself (`case "mouse": return this.gestureSettingsMouse;`), so
`viewer.gestureSettingsMouse.clickToZoom = false` takes effect immediately and
`viewer.gestureSettingsMouse.clickToZoom = originalValue` restores it, with no `setOption`-style API
needed.

**`viewport.viewerElementToImageCoordinates`/`imageToViewerElementCoordinates` require
`OpenSeadragon.Point` instances**, not plain `{x, y}` objects — the implementation calls
`.minus()`/`.rotate()` on the argument internally, which only exist on `Point.prototype`. An
event's own `e.position` on press/drag/release is already a `Point` instance (constructed
internally before the event is raised) and can be passed straight through; any point your own code
builds (e.g. two sample points to measure the current screen-px-per-image-px scale) must be wrapped
in `new OpenSeadragon.Point(x, y)` first or it throws.

**OpenSeadragon's own `canvas-key` handling does not touch the Space key** — its keydown switch
only covers arrow keys, +/-/= and Home (zoom/pan-by-arrow-key), so a custom `window`-level
`keydown`/`keyup` listener for "hold Space to pan while in a custom draw mode" has no conflict to
resolve with OpenSeadragon's own key handling.

How this was checked (reproducible): `grep`/regex over the minified source for the token
(`preventDefaultAction`, `canvas-drag`, `.dragHandler(`, `.pinchHandler(`, `gestureSettingsMouse`,
`gestureSettingsByDeviceType`, `viewerElementToImageCoordinates`, `Point.prototype`) and read a few
hundred characters either side — the minifier renames local function identifiers per closure but
never the event-name strings or the public API method names, so grepping those strings is reliable
even unminified source isn't vendored.
