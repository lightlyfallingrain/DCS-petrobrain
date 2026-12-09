# RC-3 — the toolbox on screen: the user's description

Video game add-on context: a toolbox panel over DCS World's RasterCharts in the raster chart
viewer. Light workflow (user: *"this map tool work is very iterative and experimental and
light"*).

## The user's words, 2026-12-09

> *"add tool box on screen*
> *- brown rectangle, with rounded corners*
> *- height 60% screen height*
> *- width toolbox_height/3*
> *- floating position, initially at right edge"*

Background: the UI concept (`docs/acceptance/2026-12-08-rc3-ui-concept.md`) -- tools are dragged
out of the box onto the chart and back; "toolbox slides in/out, sliver is always visible". Not
built yet; this stage is the box.

## Reading

- **T1 — A brown box with rounded corners**, lying on the screen (not the chart: it does not pan
  or zoom), above the map and its tools.
- **T2 — Height 60% of the chart area's height** ("screen" read as the map area below the top
  toolbar), **width a third of that**; re-sized when the window is.
- **T3 — Floating: dragging it moves it**, always kept wholly inside the map area; it starts at
  the right edge (8 px gap), vertically centred. A press on it never reaches the map or a tool
  under it. Its position is not remembered across a reload (not asked).
