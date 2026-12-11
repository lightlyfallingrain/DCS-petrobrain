---
name: reference_openseadragon_canvas_drag_events_and_pointer_gating
description: OpenSeadragon 4.1.1's canvas-press/-drag/-release event API -- which carry preventDefaultAction, that MouseTracker already gates canvas-drag (not canvas-press) to a single active pointer, that gestureSettingsMouse/Touch/Pen are live mutable objects, and -- correction, live-found 2026-12-08 -- that a two-finger gesture's first finger still starts an ordinary canvas-press/stroke before the second finger lands, plus flick-on-canvas-drag-end and ungated canvas-double-click needing their own gestureSettings guards.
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

**Correction, found live on a tablet (user, 2026-12-08), fixed on `fix/rc2-multitouch-dot`: the
drag-gating above does NOT cover press.** `canvas-drag`'s single-active-pointer gate (and the
`canvas-pinch` routing for two touches) is real, but it only governs *drag*. The *first* finger of
a two-finger gesture is, on its own, an ordinary one-contact `pointerdown`, so OpenSeadragon raises
an ordinary `canvas-press` for it before the second finger ever lands — `onPress`'s `beginStroke`
already ran. `MouseTracker` binds `pressHandler` (raises `canvas-press`) and
`nonPrimaryPressHandler` (does not) separately, so only the primary pointer's press ever reaches
`canvas-press` — there is no *second* `canvas-press` to guard against, but the *first* one already
started a stroke the drag-gating never sees. The fix: native capture-phase `pointerdown`/`pointerup`/
`pointercancel` listeners on an ancestor of OpenSeadragon's own `canvas`/`container` (so they fire
before OSD's trackers, confirmed by DOM containment, not timing luck), counting concurrent touch
`pointerId`s and cancelling any already-active stroke the moment a second one lands. **So the advice
above — "does not need to count active pointers" — holds for drag only; a press-driven stroke still
needs its own multi-touch guard.** Full account: `plans/rc2-chart-drawing/review-multitouch-fix.md`.

**Also found in the same fix round:** `canvas-double-click`'s handler is not gated by
`preventDefaultAction` from any handler at all — `dblClickToZoom` must be turned off explicitly via
`gestureSettings*`, the same mechanism as `clickToZoom`, if a double-tap must not zoom while
drawing. And OpenSeadragon's touch **flick** (momentum pan) fires on `canvas-drag-end`,
independently of whatever `canvas-drag` itself did — cancelling the drag does not cancel the flick;
`gestureSettings*.flickEnabled` must be turned off separately. Per-pointer-type defaults that matter
here: `flickEnabled` is `true` for touch only (`false` for mouse/pen); `dblClickToZoom` is `true`
for touch only; `clickToZoom` is `true` for mouse and pen, `false` for touch.
