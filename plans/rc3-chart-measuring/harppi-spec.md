# RC-3 later stage — the harppi (drawing compass): the user's description

Video game add-on context: a measuring and drawing tool over DCS World's RasterCharts in the
raster chart viewer.

Captured 2026-12-08, before planning. The user's words are the spec. This follows the ruler stage
and is not built yet.

## The user's words

The user showed a photo of a steel bow compass. It has a brass pivot at the top, a curved quadrant
bow with a brass locking screw between the arms, one sharp needle leg, and a pencil held in a
clamp on the other leg. The photo is not committed, because it is a third-party product image.

> *"For harppi, I imagine something like this.*
> *We could give it km scale to be read from the curved part.*
> *And it'd hold red, blue or black marker.*
> *Mouse wheel sets km, ie arm separation.*
> *Drag the sharp arm to position on map (glass) and it stays there.*
> *Drag the top part and it rotates around the sharp point.*
> *Drag from the marker and it rotates around sharp point and draws where the marker end is while
> mouse button is pressed."*

## Reading

- **A drawing compass, not plain dividers.** *Harppi* covers both in Finnish; this one carries a
  marker. It measures distance (the arm separation, read on the quadrant's km scale) and it
  draws arcs and circles of that radius.
- **Pilot value:** a threat or range ring of a known radius around a site, or a distance arc
  from a point. This is a classic pre-computer planning task.
- **Controls:**
  - The wheel sets the separation in km.
  - Dragging the needle places it, and it stays there.
  - Dragging the top (pivot) swings the tool around the needle without drawing.
  - Dragging from the marker swings it around the needle *and* draws, while the button is
    held.
- **The drawn arc becomes ink:** presumably an ordinary RC-2 stroke in the marker's colour, so
  Undo and Clear treat it like any other stroke. Its points are chart-anchored. To confirm.
- **No on-screen readout** (U5 holds). The km are read off the engraved quadrant scale.

## Open questions (asked 2026-12-08)

1. **Zoom with the needle placed.** The wheel sets a distance in km. When the chart zooms, does
   the km setting hold, so the arms open or close on screen? Or does the screen spread hold, so
   the km reading changes, like the ruler on the glass? And does the needle stay on its chart
   point when the chart pans, or on the glass?
2. **Touch:** with no wheel on a tablet, how is the separation set? A two-finger pinch on the
   harppi is the obvious analogue to the ruler's twist.
3. **Marker colour:** set on the harppi itself, or taken from the RC-2 colour swatches?

## Answers — user, 2026-12-08

> *"1 - km setting*
> *Needle fixed on glass for now, needs testing.*
> *2 - one finger holding sharp and and the other marker end -> movement sets spread*
> *3 - from toolbar"*

- **H1 — The km setting holds through zoom.** The arms open or close on screen as the scale
  changes, so the drawn radius is the same ground distance at any zoom.
- **H2 — The needle stays on the glass for now** when the chart pans or zooms, the same as the
  ruler. The user flags this as **needing testing**; staying on the chart may turn out to be
  better. Keep the choice in one place so it can be switched.
- **H3 — Touch spread:** one finger holds the needle end and another the marker end, and moving
  them sets the spread. This is the physical way to open a compass.
- **H4 — The marker colour comes from the RC-2 toolbar's selected colour.**

Not yet settled, for the stage's plan: how the harppi comes out and is put away (presumably a
toolbar button, like the ruler); its on-screen size; the km range the wheel covers, and its step
and acceleration; and what happens to the spread at the extremes of zoom.
