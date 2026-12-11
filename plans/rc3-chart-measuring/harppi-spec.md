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

## Re-settled after the ruler stage — user, 2026-12-09

The ruler stage changed the ground rules: no wheel or twist rotation for any tool (U18), tools lie
on the chart (U20), several instances (U22), tools persist (U23), a tools config file (U27), and
yellow circles as drag handles (U19). Asked: set the spread with a yellow circle on the hinge
(needle fixed), or keep the wheel; are the other drags still right with the harppi on the map;
should it be in `tools-config.json`. The user:

> *"1 - lets try the circle and test*
> *2 - yes*
> *3 - yes"*

- **H5 — The spread is set by dragging a yellow circle on the hinge** (the pivot at the top),
  with the needle fixed. To be tested live. This replaces the wheel (H-spec's *"Mouse wheel sets
  km"*); the wheel over the harppi zooms the chart like anywhere else (U18).
- **H6 — The other drags stand:** drag the needle to move the harppi (it stays where put); drag
  the top to swing it around the needle without drawing; drag the marker end to swing it around
  the needle and draw an arc while the button is held.
- **H7 — The harppi lies on the chart (U20), superseding H2** ("needle on the glass"). The needle
  stays on its chart point through pan and zoom; with H1 (km holds) the whole harppi scales with
  the chart like the ruler.
- **H8 — `tools-config.json` gets a `harppis` list; the first entry is used** (as U27 for rulers).
  Fields to be fixed by the plan (e.g. maximum spread, the km step the spread snaps to).
- Multiple instances, add/remove and persistence as for the ruler (U22, U23).

## Live test of the first build — user, 2026-12-09

> *"Harppi:*
> *\* I like it*
> *\* swap how x and y axis drag work on the yellow circle*
> *\* the numbers are way too large , see image"*

The screenshot showed the bow's km numbers drawn huge and piled on top of each other near the
marker side, and the minor ticks so dense they merge into a solid band.

- **H9 — The hinge circle sets the spread by its movement along the needle–marker line**
  (the harppi's own x axis), not by its height above it: the hinge sits above the midpoint, so
  spread = 2 × its along-line position. Moving it across the line does nothing.
- **H10 — Bow numbers small, placed outside the bow, and only where they fit; minor ticks hidden
  when closer than a few screen px.**

- **H11 — Ticks and numbers on the marker side of the bow only; the arc stays full width**
  (user, 2026-12-09: *"we do'nt need ticks on the negatice numbers, but keep the arc"*).
- **H12 — The bow number size is configurable** (user, 2026-12-09: *"make the text (number) size
  configurable"*): `label_size_km` in the first `harppis` entry, the text height on the map in km
  (default 0.9). ~~It still shrinks to fit between majors.~~ Superseded by U28: the configured
  size wins, with no cap from the tick spacing.
- **H13 — Configurable minor and major bow ticks** (user, 2026-12-09: *"harppi need minor and major
  ticks as well. numbers for major ticks only."*): `minor_tick_km` (required; the spread snaps to
  it; the older `spread_step_km` is still read when it is missing) and `major_tick_km` (optional,
  default 10 x minor, at least the minor), the same names as the ruler's. Numbers on majors only.
  Minor ticks closer than 3 screen px are still hidden at low zoom.
- **H14 — The snap step and the minor tick are separate** (user, 2026-12-09: *"minor tick is now
  also step. Separate them."*). Supersedes H13's "the spread snaps to it": `spread_step_km` is the
  snap step, `minor_tick_km` the short drawn tick; either may be left out and takes the other's
  value. The tick-count cap applies to the minor ticks.
- **H15 — Shift + drag on the pen end sets spread and bearing together** (user, 2026-12-09):
  > *"adjusting lenght: shift + drag on \*pen end circle\* makes the pen end follow mouse pointer.
  > pointy end fixed on map. Free adjustment of roation and length by moving mouse cursor while
  > shift and mouse left button are pressed. touch sreen: TBD"*

  The needle stays put; the pen end sits exactly under the pointer, so the spread is the
  needle-to-pointer distance, not snapped to `spread_step_km` ("free adjustment"), clamped to
  0.05 km .. `max_spread_km`. Shift is read on every move: releasing it mid-drag returns to the
  plain swing. While Shift adjusts, the pen does not draw, and a stroke already open is ended so
  no jump line is drawn. Touch: TBD (user).
- **H16 — Shift + drag on the needle keeps the pen end fixed** (user, 2026-12-09):
  > *"the sharp end: if dragged with shift pressed, keep pen end fixed and allow free rotation and
  > adjustment. if shift not pressed, moves harppi around"*

  The mirror of H15: the needle follows the pointer (keeping the grab offset, so engaging Shift
  causes no jump), the pen end stays put, spread unsnapped and clamped to 0.05 km ..
  `max_spread_km` (at the limit the needle stops on the pointer's bearing from the pen). Shift is
  read live, as for the ruler (U31): releasing it mid-drag resumes the move from where the harppi
  now is. Touch: TBD.

## Approval — user, 2026-12-09

> *"approved. review, merge."*

Live-tested by the user on `feature/rc3-harppi` at c7024c6c (harppi H1–H16, ruler U28–U31, config
documentation U29, Cmd-Z / Ctrl-Z undo U32). Touch gestures for H15/H16/U31 remain TBD.

## Look of a real compass — user, 2026-12-09 (after merge)

- **H17 — The harppi looks like a real drawing compass** (user, with a photo of a metal school
  compass: black grip on top, black hinge block with a bolt, two flat metal arms, one ending in a
  stepped steel needle point, the other carrying a pencil/pen in a knurled clamp):
  > *"Harppi UX improvements. See image. Make it look kinda like that with arms that have width.
  > One with pointy end the the other pen (put the pen in it)."*

  Drawn, not imaged (the photo is not committed). Arms are tapered flat bars with width
  (proportional to the arm length, so they scale with zoom like the rest of the tool); the needle
  arm ends in a narrow steel point at the needle; the pen arm holds a pen in a dark clamp, pen
  body and tip in the selected marker colour, its tip at the marker point. A dark hinge block
  with the yellow hinge circle as its bolt, and a black grip above the hinge pointing away from
  the needle-pen line. Hit zones and gestures unchanged (the grip sits inside the existing
  pivot/"top" swing zone). The bow scale stays.
- **H18 — Arc on top, and a reading index on the pen arm** (user, 2026-12-09: *"arc on top of the
  arms and a center mark on the pen arm for the arc so that value can be read precicely"*). The
  bow scale is drawn after the arms; a short red mark on the pen arm's centre line crosses the bow
  where that arm's axis meets it -- by construction exactly at the tick for the current spread.
- **H19 — No handle circles drawn** (user, 2026-12-09: *"remove the yellow (and other) circles from
  harppi, I'll guide click redesign"*). The yellow hinge circle is no longer drawn (the needle and
  marker dots already went with H17). Hit zones and gestures are unchanged -- and now invisible --
  until the user-guided click redesign.

## Click redesign — user, 2026-12-09

- **H20 — Whole parts are the grab targets** (user, verbatim):
  > *"click redesing:*
  > *\* sharp arm \* drag moves the whole harppi (black circle behaviour extended to whole arm)
  > \* while shift is pressed, pen point is fixed on map, free rotate and scale following mouse
  > pointer*
  > *\* pen arm: \* drag rotates harppi, sharp end fixed on map (pen circle behaviour extended to
  > whole arm) \* while shift is pressed, sharp point is fixed on map, free rotate and scae
  > following mouse pointer.*
  > *\* pen part of harpi: \* click + drag = draw with selected color \* pen part color is selected
  > drawing color \* no shift behaviour change"*

  Built as (main loop's reading, stated to the user):
  - **Needle arm** (the whole flat bar and its point): drag moves the harppi. With Shift, the pen
    point stays fixed and the grabbed spot follows the pointer: rotation and spread change
    together about the pen point (a rotate-and-scale about it), unsnapped.
  - **Pen arm** (the metal bar from the hinge to the pen): drag swings the harppi about the
    needle, without drawing. With Shift, the needle stays fixed and the grabbed spot follows the
    pointer (rotate-and-scale about the needle), unsnapped.
  - **Pen** (pen body, clamp and tip): drag swings about the needle and draws in the selected
    colour (hand mode: swings only). Shift changes nothing here. Supersedes H15.
  - All drags are grab-relative, so pressing anywhere on a part causes no jump.
  - The hinge block and grip keep the swing-without-drawing (pivot) behaviour. The invisible
    hinge spread circle (H9) is removed: Shift-drags now set the spread.
  - Live Shift switching (U31) applies to both arms.
- **H21 — With Shift, the grabbed spot of the arm stays under the cursor** (user, 2026-12-09:
  *"when shift dragging, the point of the arm where shift was pressed should follow mouse
  cursor"*). H20's first build applied a uniform rotate-and-scale about the fixed point, but the
  arms keep their length, so the hinge (and every point on an arm) moves non-uniformly as the
  spread changes and the grabbed spot drifted. Now the spot is recorded on the arm (fraction along
  it from the hinge, offset across it) when Shift engages, and each move solves for the spread and
  bearing that put that spot under the cursor. Where the cursor is out of reach (spread at 0.05 km
  or max_spread_km) the spread stops at the limit and the bearing still follows.
- **H22 — The pen takes the new colour at once** (user, 2026-12-09: *"when drawing color is
  selected from tool bar, immediately change harppi pen color to match"*). Selecting a colour (or
  hand mode, incl. by right-click) repaints the tools straight away (drawing.js `onModeChange`,
  wired to `chartTools.redraw()` in index.html); before, the pen changed only on the next redraw.
- **H23 — The scale is a metal band; shorter ticks** (user, 2026-12-09: *"make the km arc have a
  background, like it's a metallic arc with scale and number on it. Shorten the ticks."*). A
  brushed-metal annular band (radial gradient) behind the arc, its ticks and numbers, sized to
  cover the major ticks inside and the numbers outside, slightly longer than the scale at both
  ends; drawn over the arms. Ticks halved: minor 1/12, major 1/6 of the bow radius.
- **H24 — The scale band is grabbable and only moves the harppi** (user, 2026-12-09: *"make the
  band grabbable. It just moves the tool around when dragging, nothing else"*). The band is a hit
  zone (`{zone: "body", part: "band"}`), checked after the pen and the hinge/grip and before the
  arms (it is drawn over them). It moves the harppi; Shift does nothing on it: chart-tools.js now
  passes the pressed zone to `shiftDragStart(point, zone)`, the harppi refuses for the band, and a
  refused Shift drag simply keeps moving. Hit test and drawing share `bowBandExtent`.

## Approval of the compass look and click redesign — user, 2026-12-09

> *"quick review, then merge. Next compass rose. After that eraser."*

Live-tested by the user on `feature/rc3-harppi-look` (H17–H24, U33). Next in RC-3: the compass
rose (`compass-rose-spec.md`), then an eraser.

## Shift at the press on the pen — user, 2026-12-09

> *"harppi - add: if shift is held when mouse drag starts on pen part -> no drawing, but the pen
> hand rotate/scale beahviour. if shift is pressed while dragging harppi pen part -> no effect,
> not eraser either"*

- **H25 — Shift held at the press on the pen: rotate and scale, no drawing.** The drag behaves as
  a Shift drag on the pen arm (H21: needle fixed, the grabbed spot follows the pointer) for its
  whole length; Shift released mid-drag changes nothing. Without Shift at the press the pen draws
  as before (H20), and Shift pressed mid-drag has no effect -- the drawing toolbar's Shift-eraser
  (E6) does not apply to the harppi's stroke, and no pointer pen/eraser is drawn while the
  harppi's stroke is open (tool cursor P4).
