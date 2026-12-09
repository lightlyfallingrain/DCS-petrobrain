# RC-3 — a pen and an eraser at the pointer: the user's description

Video game add-on context: the pointer look while drawing over DCS World's RasterCharts in the
raster chart viewer.

Captured 2026-12-09, after the eraser stage merged.

## The user's words

> *"take the pen that the harppi -tool draws on screen.*
> *When pen tool is active, draw a pen like that on screen. Tip of pen follows mouse cursor. Pen
> color = draw color.*
> *When eraser is active, visualuze an eraser respectively.*
> *When hand tool is active, show neither.*
> *When pen tool is activea and mouse is over another tool (ruler, harppi, rose) not not show the
> drawing tool pen (=drawing disabled). (harppi will show it's own pen)"*

## Reading (stated to the user before building)

- **P1 — The pen.** The harppi's pen shape (a body in the drawing colour, a wooden cone, a
  coloured tip), its tip on the pointer, tilted as a pen held in a right hand. Fixed size on
  screen, so it reads at any zoom. The system cursor is hidden while it shows.
- **P2 — The eraser.** A rubber block, its working end on the pointer; the dashed circle (E5)
  stays, since it shows exactly what a rub clears. Also shown for Shift held with a pen (E6).
- **P3 — Hand: neither.** The normal cursor.
- **P4 — Over a tool: neither.** Where a press would grab a ruler, harppi or rose (the same
  decision chart-tools.js makes on a press, including the ruler snap band where a pen draws), the
  pen or eraser is not shown and the normal cursor is back.

## Hand at the cursor — user, 2026-12-09

> *"in hand mode, draw hand at cursor when on map"*

- **T16 — In hand mode the toolbox's hand picture is drawn centred on the pointer** while it is
  over the map (over tools too, since a press there grabs them), replacing the system cursor.
  Supersedes P3's "show neither" for hand mode.
