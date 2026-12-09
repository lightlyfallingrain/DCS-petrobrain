# RC-3 — the eraser: the user's description

Video game add-on context: an eraser for the marker drawing over DCS World's RasterCharts in the
raster chart viewer.

Captured 2026-12-09. The user's order: *"quick review, then merge. Next compass rose. After that
eraser."*

## The user's words

Asked whether it removes whole lines or rubs like a real rubber, and what it can touch:

> *"1 - like real rubber. Aren't lines just pixel locations, not vector in this tool? So, just set
> the pixels back to transparent.*
> *2 - yes, drawing layer only"*
>
> *"key '0' for eraser"*

## Reading

Strokes are vectors here (a point list per stroke, redrawn every frame at the current zoom), not
pixels. "Set the pixels back to transparent" is built as exactly that, in vector form:

- **E1 — An eraser stroke clears to transparent.** Dragging in eraser mode records an eraser
  stroke in the active layer; it is drawn with the canvas's "destination-out", so whatever that
  layer drew under it becomes transparent. Only what is under it goes; a line crossed in the
  middle appears split in two. It stays put across zoom and pan like any stroke, and Undo /
  Cmd-Z removes it, bringing back what it erased.
- **E2 — The drawing (active) layer only.** Each layer is composed on its own before it reaches
  the overlay, so an eraser stroke never clears another layer's lines.
- **E3 — A mode beside the pens.** An "Eraser" button in the drawing toolbar, and key `0`
  (configurable in `tools-config.json` `keys`, like the pen keys). While erasing, the harppi pen
  does not draw and tool bodies grab as in hand mode; the eraser never snaps to a ruler edge.
- **E4 — Size, first cut.** 1 km wide on the map (the pen is 0.5 km), set in `tools-config.json`
  `eraser.width_km`. Each eraser stroke keeps the width it was made with.

## Showing the eraser's size — user, 2026-12-09

> *"to show eraser size, draw black narrow circle outline for the affected area, make it dashed
> line"*

- **E5 — A dashed circle shows the eraser.** In eraser mode a narrow, black, dashed circle follows
  the pointer over the chart, its diameter the eraser's width at the current zoom (the area a rub
  there would clear). It is gone outside eraser mode and when the pointer leaves the chart.
