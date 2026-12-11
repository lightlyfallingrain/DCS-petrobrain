---
name: project_rc2_osd_gesture_settings_sibling_key_gap
description: RC-2 fix/rc2-multitouch-dot's second commit swept clickToZoom+flickEnabled off gestureSettingsMouse/Touch/Pen for a reported bug but missed sibling key dblClickToZoom on the same objects, leaving the same hazard class (draw mode moving the map) open via canvas-double-click
metadata:
  type: project
---

`fix/rc2-multitouch-dot`'s second commit (`070c6dd4`) fixed a reported bug ("drawing a long line
also pans the map," caused by OpenSeadragon's `flickEnabled`) by disabling `clickToZoom` and
`flickEnabled` on `viewer.gestureSettingsMouse`/`Touch`/`Pen` while in draw mode. It stopped one key
short: `gestureSettingsTouch.dblClickToZoom` defaults to `true` and is wired to a completely
separate OSD event (`canvas-double-click`, not gated by `drawing.js`'s `preventDefaultAction`
mechanism at all), so a quick double-tap in draw mode on touch still zooms the view — the same
defect family (draw-mode input moving the map) the commit was written to close, on the same
platform, via a sibling key on the exact object the fix was already editing.

**Why:** OpenSeadragon's `gestureSettingsMouse`/`Touch`/`Pen` objects each carry ~10 related keys
(`clickToZoom`, `dblClickToZoom`, `dblClickDragToZoom`, `flickEnabled`, `pinchToZoom`, ...), several
of which independently cause the view to move on input that "should" only draw. A fix driven by one
reported symptom tends to disable exactly the key that produced that symptom and stop there, rather
than asking "what else on this same settings object can move the view in this mode." The project's
`CLAUDE.md` tuning-constant review step already has a name for this shape of gap ("cross-key
couplings" — individually-fine values that are jointly wrong); this is the same failure pattern
applied to a boolean settings sweep rather than a numeric constant pair.

**How to apply:** when a fix touches a named subset of keys on a settings/options object shared
across sibling device types or channels (OSD's three `gestureSettings*` objects, or anything with a
similar "per-type copy of the same schema" shape), check the **other** keys on that same object for
the same hazard class before approving — not just the keys the bug report named. For OSD
specifically: `clickToZoom`, `dblClickToZoom`, `dblClickDragToZoom`, and `flickEnabled` are the four
keys that can move the viewport from input OSD treats as a click/tap/drag/flick rather than an
explicit pinch/scroll; a "draw mode never moves the map" fix needs all four considered, with a
stated reason for any left alone (as `dblClickDragToZoom` correctly was here, since it's already
gated by the pre-existing `canvas-drag` `preventDefaultAction` check).
