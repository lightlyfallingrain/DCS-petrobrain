# RC-3 UI concept from the user (2026-12-08)

The user sent a mock-up, a screenshot of the viewer with tools drawn over it, captioned:

> *"UI concept. Certainly not final, but the general idea."*

The image is not committed: it contains DCS chart tiles, which belong to Eagle Dynamics. What it
shows, described:

- **The chart, with tools lying on it at chart scale**: a drawing compass (harppi) with a marker on
  one arm; a compass rose drawn in pink, with degree marks on its rim and a centre mark; a ruler
  laid at an angle; freehand marker lines (a dark brown route on Cyprus).
- **A toolbox on the right edge**: a rounded, ochre/brass-coloured vertical panel with a
  harppi, a compass rose, **three rulers of different lengths**, and **three pencils labelled
  red, green and black**. A sticky note on it reads: *"toolbox slides in/out. sliver is always
  visible to indicate it exists"*.
- **An overview map (minimap)** in the top-right corner of the chart, with a red rectangle marking
  the current view.
- The existing top toolbar (Terrain, Tier, colour swatches, Hand, Undo, Clear, Ruler) is still
  present in the mock-up.

## Reading

- Tools are taken from a toolbox, not added by toolbar buttons. Presumably a tool is dragged out
  of the box onto the chart, and dragging it back puts it away (this matches the "drag onto its
  button to remove" rule, U22, with the box as the button).
- Several ruler lengths are in the box, consistent with *"we'll need different lenght rulers"*.
- Pencils rather than marker swatches; the colours shown are **red, green and black**, while the
  build has red, **blue** and black. To ask whether green replaces blue.
- The minimap is a new element.

This is a direction for the later UI pass (U7, "the look later"), not a change to the batch
being built now. To explore with the user when the look is taken up.

## Answers (2026-12-08)

> *"keep blue, not green.*
> *taking/returning - yes, drag from box  and back to box*
> *the small overview map already exist, we have it."*

- Pencil colours stay **red, blue and black**; green in the mock-up is not wanted.
- A tool is **dragged out of the box** onto the chart and **dragged back into the box** to put it
  away.
- The minimap is the existing OpenSeadragon navigator, not new work.
