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
