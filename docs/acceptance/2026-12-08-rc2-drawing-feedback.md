# RC-2 drawing — first live check feedback, 2026-12-08

Video game add-on context: the raster chart viewer's drawing layer over DCS World's RasterCharts.

Tested on `main` after RC-2 merged (`de8a6134`).

## The user's words

> *"two finger tap, for zoom and pan, also leaves a drawing dot -> should not"*

## Reading

The plan's claim was that two-finger pan and zoom never draw (U2). That rested on OpenSeadragon routing
a two-contact gesture to `canvas-pinch` instead of `canvas-drag`, and that part holds. The gap is the
moment **before** the second finger lands. The first finger is a one-contact press, so
`canvas-press` begins a stroke, and `beginStroke` puts it in the store at once. Nothing cancels it
when the second finger arrives, so the release keeps a one-point stroke, which is the dot. A
two-finger pan that moves the first finger slightly before the second lands would leave a short
line for the same reason.

The behaviour wanted is unambiguous: **a gesture that ever has two or more touches on the chart draws
nothing.** A one-finger tap still leaving a dot was not objected to, so it is unchanged.

Fix: `fix/rc2-multitouch-dot`.

## Second report, same session

> *"on tablet, drawing a long line *also pans the map* -> drawing must not pan map"*

### Reading

Checked in the vendored OpenSeadragon 4.1.1. The drawing handler cancels `canvas-drag`, so the drag
itself does not pan. OpenSeadragon's **flick** (momentum pan) runs separately, on
`canvas-drag-end` when the finger lifts with enough speed (`flickMinSpeed` 120 px/s). It is on by
default for **touch only** (`gestureSettingsTouch.flickEnabled: true`; mouse `false`), which is why
the mouse looked fine in RC-2's own testing and the tablet did not, and why a long stroke is the one
that triggers it.

Fix, same branch: draw mode turns off `flickEnabled`, as well as `clickToZoom`, for mouse, touch and
pen, and restores each one's own value on leaving draw mode. Pen `clickToZoom` was also on by
default, which would have let a stylus tap zoom while drawing.

Wanted, unambiguous: **in draw mode a one-finger or pen stroke never moves the map**, during the
stroke or after the finger lifts.
