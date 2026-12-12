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
built yet; this stage is the box. **Superseded 2026-12-09** by the user: *"replaced by the toolbox
that was just implemented"* -- T9's push-partly-off-screen box is the slide-out, so no separate
slide-in/out is planned.

## Reading

- **T1 — A brown box with rounded corners**, lying on the screen (not the chart: it does not pan
  or zoom), above the map and its tools.
- **T2 — Height 60% of the chart area's height** ("screen" read as the map area below the top
  toolbar), **width a third of that**; re-sized when the window is.
- **T3 — Floating: dragging it moves it**, always kept wholly inside the map area; it starts at
  the right edge (8 px gap), vertically centred. A press on it never reaches the map or a tool
  under it. Its position is not remembered across a reload (not asked).

## Buttons into the box — user, 2026-12-09

> *"move all tool buttons into tool box. Leave terrain selection and tier in top bar"*

- **T4 — Every tool button lives in the toolbox:** pen colours, Hand, Eraser, Undo, Clear, the
  layers (+ Layer and the layer rows), Ruler, Harppi, Rose and Clear tools, stacked down the box
  at its width (it scrolls if they do not fit). The top bar keeps Terrain, Tier and the status
  text. A press on a button or layer row works as before; only the box's own background drags
  it. Dragging a tool onto its button in the box still puts it away (U22): chart-tools.js now
  captures the pointer for a tool drag, so the drag carries on over the box.

## Putting a tool away — user, 2026-12-09

> *"dragging any tool into the toolbox (mouse release inside toolbox area) will remove that tool
> from map, return it to toolbox"*

- **T5 — A tool dragged (moved) and released anywhere inside the toolbox is put away:** removed
  from the map. Applies to a move of any tool (ruler, harppi, rose); a release outside the box
  just ends the move. The drop on the tool's own button (U22) still works, being inside the box.
  "Return it to toolbox": nothing shows in the box yet; tools are still added with their buttons.

## Tools over the box while dragging — user, 2026-12-09

> *"when dragging draw the tools on top of toolbox"*

- **T6 — While a tool is being dragged, the tools are drawn above the toolbox**, so the dragged
  tool stays visible over it until it is released (and put away, T5). At rest the box is on top.

## Taking a tool out — user, 2026-12-09

> *"on mouse left button down event on a tool button, spawn that tool at mouse location and
> activate state: dragging it with mouse. mouse left button up: if released within toolbox area,
> returns tool to toolbox, otherwise stop move mode."*

- **T7 — Press on a tool button (Ruler, Harppi, Rose): a new tool appears centred on the pointer
  and moves with it** while the button is held. Released inside the toolbox it is put away (T5);
  elsewhere it stays where it was dropped. The old click-to-add at the view centre is replaced
  for the mouse (a keyboard Enter on the button still adds one at the view centre).

## Pictures of the tools — user, 2026-12-09

> *"At bottom of tool box, put image of rose and above it harppi. Fit to tool box width with same
> margin as buttons have."*

- **T8 — The harppi and, below it, the rose are drawn at the bottom of the box**, each the
  buttons' width, with the tools' own drawing code (the harppi fully open and upright, its pen in
  the selected colour). Redrawn when the box is resized, the config loads, or the pen colour
  changes. The box scrolls (thin scrollbar) when everything does not fit -- at a 700 px tall
  window the rose is below the fold. Pictures only so far: they do nothing when pressed.

## Partly off screen — user, 2026-12-09

> *"tool box can be pushed out of screen area in horizontal direction. 30% (configurable) of it's
> width must always remain visible."*

- **T9 — The box may be dragged partly off the left or right edge; at least 30% of its width
  always stays on the map area.** Vertically it stays wholly inside, as before. The share is
  `tools-config.json` `toolbox.min_visible_fraction` (0.05-1, default 0.3; documented there).
  Supersedes T3's "always kept wholly inside" for the horizontal direction.

## Taking a tool out by its picture — user, 2026-12-09

> *"similar to how tool button behaves, drag from the image spawns the tool"*

- **T10 — A press on the harppi or rose picture takes that tool out, exactly as its button
  does (T7):** the tool appears centred on the pointer and moves with it; released in the box it
  is put away. The pictures no longer drag the box.

## The ruler's picture — user, 2026-12-09

> *"ruler as image as well, above harppi"*

- **T11 — A picture of the ruler, lying flat, above the harppi's**, the buttons' width, drawn by
  the ruler's own code; pressing it takes a ruler out (T10).

## Pictures replace the buttons — user, 2026-12-09

> *"remove button for: ruler, harppi, rose. Keep images and their functionality"*

- **T12 — No Ruler, Harppi or Rose buttons.** A tool is taken out by pressing its picture
  (T10/T11) and put away by releasing it in the box (T5). Supersedes T7's button press.

## Pens in the box — user, 2026-12-09

> *"above ruler, 3 pens for the 3 colors. Remove the buttons."*

- **T13 — Three pens (red, blue, black) lie in the box above the ruler**, drawn like the pointer
  pen (P1), flat, tip to the left, the box's width. Clicking one selects that colour (as the
  swatch did); the selected one is highlighted; they dim off the 32m tier. The colour swatch
  buttons are gone. Keys 1/2/3 and Shift-to-erase are unchanged.

## Hand and Eraser below the pens — user, 2026-12-09

> *"eraser and hand between pens and ruler"*

- **T14 — The Hand and Eraser buttons sit between the pens and the ruler picture.** Undo,
  Clear, layers and Clear tools stay at the top.

## Hand and Eraser as pictures — user, 2026-12-09

> *"replace hand and eraser buttons with images, as with the other tools"*

- **T15 — Hand and Eraser are pictures, side by side between the pens and the ruler**: an open
  hand, and the pointer eraser (P2) lying flat. Clicking selects the mode; the selected one is
  highlighted like the selected pen; they dim off the 32m tier.

## No Undo button — user, 2026-12-09

> *"remove undo button, nothing replaces it"*

- **T17 — The Undo button is gone.** Ctrl/Cmd+Z still undoes the last stroke on the active layer.

## Clear tools as a bin — user, 2026-12-09

> *"clear tools: - swap button for a drawing - drawing: the tools in a trash bin - position at
> bottom of tool box"*

- **T18 — Clear tools is a picture of a bin with a ruler, the rose's rim and a harppi leg
  sticking out, at the very bottom of the box.** Clicking it removes every tool from the map, as
  the button did.

## Narrower box — user, 2026-12-09

> *"toolbox width *= .7"*

- **T19 — The box is 0.7 x its earlier width: height x 0.7 / 3.** Supersedes T2's width.

## A frame to hold it by — user, 2026-12-09

> *"add wide margin to toolbox, lighter brown. dragging on it drags the tool box"*

- **T20 — A 12 px lighter-brown frame around the box, inside its dark outline.** Pressing on the
  frame drags the box (it is the box's own border, so T1's drag takes it). The contents are
  inset by the frame.

## Height fits the contents — user, 2026-12-10

> *"next, toolbox UI finesse - I like it's on screen width now. Make height suitable to fit the
> tools but not have extra"*

- **T21 — The box is as tall as its contents, no empty space**, capped at the map's height (it
  scrolls beyond that). Width unchanged (T2/T19: a share of the map height). The bin picture now
  scales with the box like the other pictures. Supersedes T2's fixed 60% height.

## Wood — user, 2026-12-10

> *"it's made of wood. Texture it to look like wooden tool box, a pencil case. 70's soviet"*

- **T22 — The box looks like a varnished wooden pencil case:** an orange-amber lacquered frame
  with vertical grain around a darker stained well, sunk in by an inner shadow, with a faint
  varnish sheen across it. Grain is drawn by an inline SVG noise filter in the CSS (no image
  files). First cut; decals or a lid line could follow.

- **T23** (user, 2026-12-10: *"a bit stronger wood pattern, weathered"*): stronger, higher-contrast
  grain; dark stain blotches and pale scratches over both frame and well; a faint worn-light
  inner edge on the frame.

## Worn Soviet drafting tools — user, 2026-12-10

> *"make the tools themselvel look 70's soviet and used/weathered. both in toolbox and on map"*

- **T24 — The ruler, harppi and rose look like a used 70s Soviet drafting kit, on the map and in
  the toolbox** (same drawing code):
  - ruler: aged amber-yellowed celluloid, still see-through, faded black ink, a half-worn
    "ГОСТ 17435-72 СССР" mark along its lower edge (shown when there is room);
  - rose: the same amber celluloid disc (a little less see-through than the pink one), faded ink;
  - harppi: dull, slightly warm nickel-plated steel arms and bow;
  - all three: scratches, scuffs, specks and faint stains fixed to the tool (they move and turn
    with it and keep their size on it as the chart zooms, down to a floor), and numbers in a
    narrow slanted drafting lettering.
  Ticks and numbers stay drawn on top of the wear, so readings are unchanged. Pens, eraser, hand
  and bin are not changed yet.

- **T25** (user, 2026-12-10: *"pens, eraser, trashcan - them too, same stylishing"*): the same
  worn 70s Soviet styling for
  - pens (pointer pen, toolbox pens, the harppi's pen): hexagonal pencils, yellowed and dulled
    lacquer in the drawing colour with a facet highlight, chips and scratches, a hand-sharpened
    wooden cone, a darker cut end (the drawn line's colour is unchanged);
  - eraser (pointer and toolbox): greyed, grimy rubber darkest at the rubbing end, in a faded,
    scuffed blue paper sleeve;
  - bin: a dented, chipped, faded-green painted-tin bin holding the amber ruler and rose and a
    nickel harppi leg.
  The hand is unchanged (not named).

- **T26** (user, 2026-12-10: *"pen can be clicked to active as is now. add: dragging pen from tool
  box activates it"*): pressing a toolbox pen selects it at once, so dragging it out of the box
  brings that pen onto the map (the pointer pen follows); a click still works as before.

- **T27** (user, 2026-12-10: *"eraser too"*): the same for the toolbox eraser -- pressing it selects it, so it can be dragged out onto the map.

- **T28** (user, 2026-12-10: *"tool box default initial location bottom right corner, fully visible"*): the box starts in the bottom-right corner of the map, 8 px from both edges, wholly on screen. Supersedes T3's vertical centring.

## Main use range — user, 2026-12-10 (deferred)

> *"helicopter flight (the main use case) is usually in 100-300 km range -> that is about the map
> area on screen I look at"*

Measured against that (1600 px wide map): ruler numbers (0.45 km) drop below the 6 px draw floor
past a ~120 km view, rose numbers (0.6 km) past ~160 km, harppi bow numbers (0.9 km) past
~240 km; the 10 km rose is 50-160 px across. Options put to the user: resize the defaults for the
range (ruler 100 km x 6 km, numbers every 5 km at 1.5 km; rose 40 km radius, numbers 2 km; harppi
100 km, numbers 2 km), a readable-size floor for numbers, or both. **User: "later".** Open; the
film scratches (L16) already target this range.

**Resolved 2026-12-10 by U38** (`plan.md`): tools are sized to a share of the view when taken
out, instead of fixed km sizes.

- **T29** (user, 2026-12-10: *"draw cursor hand on top of harppi"*): the picture at the pointer
  (hand, pen or eraser) is drawn on its own canvas, `#pointer-overlay`, above the tools' canvas
  (and above a tool being dragged), so no ruler, harppi or rose hides it.

- **U46** (user, 2026-12-10: *"four directional arrow icon is often used to indicate pan tool.
  Change the hand to that, tool box and map."*): the pan tool's picture -- in the toolbox and at
  the pointer -- is a four-way arrow, cream with a dark outline (reads on any chart and on the
  wood). At the pointer it is 20 px across (was the 14 px hand): the arrow's thin shafts do not
  read at 14.

- **U49** (user, 2026-12-10: *"can you remove these buttons from the map top-left corner? I
  believe the map component itself adds them."*): OpenSeadragon's zoom-in / zoom-out / home /
  full-page buttons are off (`showNavigationControl: false`). Wheel, pinch and drag still zoom
  and pan; the navigator stays.

- **U50 — MGRS grid overlay** (user, 2026-12-10: *"Add one map tool: MGRS grid overlay -- 100 km
  x 100 km rectangle with horizontal and vertical grid line every 10 km. lines are labeled. --
  black lines -- no UI finesse yet -- keeps it 100 km x 100 km size *always* -- can be rotated.
  function: I align it with one MGRS grid, this overlay helps me see where a value reading *is*
  on the map."*; then *"extend toolbox to fit this. put this below rose"*).
  - `grid.js`, kind `grid`: a square of 100 km (3125 chart px at the 32m tier) with black lines
    every 10 km, labelled `00`..`90` and `00` again at the far edge (the first two digits of a
    5-digit MGRS easting/northing), eastings under the south edge, northings left of the west
    edge; labels turn with it and are left out when a 10 km cell is under 22 screen px.
  - Grabbed only within 6 screen px of a line, so the map between lines still pans and draws.
    Drag moves; Shift-drag or right-drag (U47) turns it about its centre. Its size is fixed and
    any persisted size is ignored. 32m tier only, like the other tools.
  - Toolbox: a picture of the grid below the rose; the box grows to fit (T21).

- **U51** (user, 2026-12-10: *"grid overlay rotation: rotation point - opposite corner"*): the
  grid overlay turns about the corner **farthest from where it was grabbed** (press near NE, it
  turns about SW), so the corner lined up on an MGRS crossing stays put. Replaces U50's
  centre rotation.

- **U52** (user, 2026-12-10: *"MGRS grid: line labels (numbers) on all sides; map-fixed font
  size for grid labels, km-scale. 2.5 km initially; only outer lines (square edges) drag and
  rotate. Inner lines are not grabbable so that they do not interfere with drawing."*): labels on
  all four sides, 2.5 km tall on the chart (hidden under 6 screen px); only the four edges grab
  the overlay, the inner lines never do.

- **U53** (user, 2026-12-11: *"style the grid tool like the rose tool. Give it edges outside the
  grid square that can be used for dragging and rotating."*): a 5 km celluloid frame round the
  square in the rose's aged amber with its wear and rim; the labels sit in the frame in the
  rose's ink and lettering; the square inside has only a faint tint and the grid lines stay black.
  The frame (and the square's edge line) is what grabs -- drag moves, Shift-/right-drag turns about
  the opposite square corner (U51); inside the square never grabs (U52).

- **U54** (user, 2026-12-11: *"the weathering and wear and tear effect in it moves when zooming
  -> remove the wear and tear effect"*): the grid's frame has no wear pattern, plain celluloid.
  (The rose and other tools keep theirs; not asked.)

- **U55** (user, 2026-12-11: *"add tick marks to the scale at the edges. long tick every 5 km,
  short every 1 km. No grid lines for them."*): black ticks from the square's edge out into the
  frame on all four sides, 1.5 km at every 5 km, 0.7 km at every 1 km, none at the 10 km lines;
  hidden when 1 km is under 3 screen px.

- **U56** (user, 2026-12-11: *"map terrain to diplay and tier can be given as url param. add url
  param to hide top toolbar."*): `?terrain=<name>&tier=<tier>` opens that chart (case-insensitive;
  unknown names fall back to the default with a console warning; the terrain menu follows);
  `?toolbar=0` (also false/no/off/hide) hides the top bar and moves the chart and layer bar up.
  E.g. `/?terrain=Syria&tier=32m&toolbar=0`.

- **U57 — snail grid overlay** (user, 2026-12-11: *"add another grid overlay tool: take the MGRS
  grid tool, copy and modify to fix the soviet snail grid system ... use MGRS squares as the
  basis; split them into 9 major squares; split each major square into 9 sub-squares; in
  practice: horizontal and vertical symmetry, thick guidelines divide section into 3 parts, thin
  guidelines divide into 9 parts ... no labels"*). Kind `snail`: the MGRS grid tool's 100 km
  square, frame, grab, turn and 1/5 km edge ticks, with thick lines at the thirds (33.3 km) and
  thin lines at the ninths (11.1 km), no labels. Built as a variant of `grid.js`
  (`createController({variant: "snail"})`) rather than a copied file, so the two cannot drift.
  The edge ticks were kept (a km scale, not labels). Toolbox: below the MGRS grid.

- **U58** (user, 2026-12-11, on the snail grid: *"no tick marks at the edges"*): the snail grid
  has no edge ticks; the MGRS grid keeps its own (U55).

- **U59** (user, 2026-12-11: *"make the guidelines red so they stand out"*): the snail grid's
  inner lines, thick and thin, are red; the square's edge stays black.

- **U60 — two-finger touch on every tool** (user, 2026-12-12: *"I'd like to be able to rotate the
  tools on touch screens. First finger press on tool -> move mode. Second finger on the tool ->
  rotate. press points keep following fingers -> natural feeling rotate "grab the tool and move
  it". Same for other tools. With harppi pressing on left and right arm lets user adjust range
  freely. Very much the existing funtionality, just adjusted for touch screen and two finger
  usage."*).
  - A second finger landing **on the same tool** that the first finger is dragging makes a
    two-finger gesture: the tool turns and moves so that both press points stay under their
    fingers. The finger distance is free, so the tool never resizes.
  - **Harppi:** one finger on the needle arm and one on the pen arm sets the spread too, with both
    grabbed spots staying under their fingers. This is H3, now built. Two fingers on one arm, on
    the hinge, or on the scale band move it rigidly like any tool.
  - When one finger lifts, the other carries on moving the tool.
  - A second finger **off** the tool keeps U18: the tool gesture is dropped, and the finger pans or
    pinch-zooms the map.
  - Touch and pen only; the mouse is unchanged.

- **U61 — harppi scale arc and head** (user, 2026-12-12: *"harppi: - the scale arc - mouse right
  click&drag = change scale - touch ui press and drag = change scale - head - drag = move harppi,
  not rotate. touch and mouse."*).
  - **Scale arc (H27):** a right-button drag, or a touch drag, along the scale band sets the
    spread. The reading follows the pointer round the arc, while the needle and the bearing stay
    put. A plain left-button drag still moves the harppi (H24).
  - **Head (H26):** the hinge block and grip move the harppi with mouse, touch and right-drag
    alike; they no longer swing it.
