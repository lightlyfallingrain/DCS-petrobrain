# RC-3 layer bar (layer UX rework) — spec

Lightweight map-tool workflow (user, 2026-12-09). DCS World video game add-on.

## Request — user, 2026-12-09

> *"next up, layer UX rework
> - add narrow bar to left side of screen. same bg color as top bar.
> - put layers there, as verical tab labels."*

- **L1 — A 30 px bar down the left edge, below the top bar, in the top bar's colour (#262626).**
  The chart area starts to its right.
- **L2 — One vertical tab per layer**, name reading top to bottom, the active one highlighted
  (blue, as before), tabs attached to the bar's right edge. Clicking a tab selects the layer; the
  checkbox at the top of each tab shows/hides it. "+" below the tabs adds a layer. The layer
  controls are gone from the toolbox. (Placement of the show/hide box and "+" are my assumption;
  the request named only the tabs.)

## Deleting a layer — user, 2026-12-09

> *"each layer tab gets a small trash can icon at bottom. Clicking on it deletes layer."*

- **L3 — A small bin at the bottom of each tab deletes that layer and its lines**, no
  confirmation. If it was the active layer, the one above it (else below) becomes active.
  Deleting the only layer leaves a fresh empty "Layer 1" (my assumption: there is always a layer
  to draw on).

## Tab click switches a layer on/off — user, 2026-12-09

> *"remove layer checkbox - click on tab enables/disables. gray out inactive tabs."*
> Asked which layer lines go on: *"top-most only. reordering will come next. Treat layer that is
> on top in tab order as active."*

- **L4 — No checkbox. Clicking a tab switches that layer on or off** (shown/hidden); switched-off
  tabs are grey. **Lines go on the top-most tab that is on** (blue); with every layer off,
  nothing can be drawn. The top tab is the layer painted on top, so a new layer appears at the
  top and is drawn on at once. Undo and Clear act on that same layer. Reordering is next.

## No Clear button — user, 2026-12-09

> *"remove clear button - deleting layer does it's function"*

- **L5 — The Clear button is gone**; a layer's bin (L3) removes it with its lines.

## Reordering — user, 2026-12-09

> *"layers can be reordered by dragging on the tab. layer order defines drawing order, bottom
> layer first, then in order upwards"*

- **L6 — Drag a tab up or down the bar to reorder; a light line shows where it will land.** The
  bottom tab is painted first, each tab above over it. A press that moves less than 5 px is
  still a click (on/off). After a move, lines go on the top-most layer that is on (L4).

## "+" on top — user, 2026-12-09

> *"the layer add '+' button to top"*

- **L7 — "+" sits at the top of the bar, above the tabs** — where a new layer appears.

## Border, not fill — user, 2026-12-09

> *"active drawing layer highlight with border color, not fill"*

- **L8 — The drawn-on tab keeps the normal dark fill and gets a bright blue 2 px border.**

## Rolling the film on and off — user, 2026-12-09

> *"would it be easy to create an animation for layer on/off? like a sheet of transparent film
> being rolled onto/off the map?"* — then, on the recommendations offered: *"yes, do it, use
> recommendations"*

- **L9 — Switching a layer on rolls it onto the map from the left edge (the tab side); switching
  it off, or deleting it, rolls it back off to the left.** A shaded tube marks the roll's edge,
  with a faint film tint trailing it; a finished layer shows only its lines, as before. 0.4 s,
  eased; `tools-config.json` `layers.roll_seconds` (0-3, 0 = no animation). Reversing mid-roll
  continues from where the film is. The map keeps panning and zooming during a roll.

- **L9 follow-up** (user, 2026-12-09: *"roll time: 1.2 s"*): default roll 1.2 s.

## The film stays faintly visible — user, 2026-12-10

> On *"If you want the sheet to stay faintly visible while the layer is on, that's a small
> addition."*: *"do this"*

- **L10 — Every layer that is on lays a faint pale-blue film tint over the whole map, under its
  lines**; while rolling, only the rolled-out part. Tints add up, so more layers on gives a
  slightly paler map. `layers.film_opacity` (default 0.06, 0-0.5, 0 = none).

## Rename — user, 2026-12-10

> *"double clip on layer name -> rename"*

- **L11 — Double-clicking a tab opens a text box beside it with the layer's name**; Enter or
  clicking away keeps the new name, Escape cancels. Names are trimmed, at most 40 characters; an
  empty name keeps the old one. A single click now waits 0.25 s before switching the layer on/off,
  so a double-click does not also switch it off and on.

## Delete by dragging to a bin — user, 2026-12-10

> *"- remove trashcan from tabs - add trashcan icon above '+' - dragging tab to trashcan deletes it"*

- **L12 — No bin on the tabs. One bin sits at the top of the bar, above "+"; dragging a tab onto
  it deletes that layer** (it rolls off, L9). While a tab is dragged the bin is outlined, and it
  turns red when the drop would delete. Clicking the bin does nothing. Supersedes L3's per-tab bin.

## Typewriter names — user, 2026-12-10

> *"font: 70's typewriter"*

- **L13 — Layer names (tabs and the rename box) in a typewriter face** from the machine's own
  fonts: American Typewriter on a Mac, Courier New on Windows, slightly spaced. Applied to the
  layer names only (my reading of the request, which came mid layer-bar work). No web font
  (LAN only); a vendored typewriter font would look more 70s, if wanted.

- **L14** (user, 2026-12-10: *"use same font for top bar"*): the top bar (labels, terrain picker,
  tier buttons, status) uses the same typewriter font.

## Weathered film — user, 2026-12-10

> *"the layer film. Add faint weathering effect. 70's soviet plastic feel."*

- **L15 — Each layer's film is old acetate:** its tint is now faintly yellowed (was pale blue), and
  it carries faint scratches and grime (the tools' wear texture) fixed to the chart, so they pan
  and zoom with the map like a real sheet. Each layer's sheet is turned and shifted by its own
  amount, so stacked sheets do not line up. The wear's strength follows `layers.film_opacity`
  (0 = no film, no wear).

## Scratches instead of texture — user, 2026-12-10

> *"change the layer weathering effect. current causes moire, remove current. light random
> scrathes instead."*

- **L16 — The film's repeating wear texture is gone (it caused moiré). Each layer's sheet has
  light, random, thin scratches instead**, fixed to the map (they pan and zoom with it), drawn as
  hairlines so nothing aliases. Scratches come in size levels, so at any zoom the view shows a
  similar number of similar-length scratches, the levels fading in and out as you zoom. Each
  layer's scratches are its own and run mostly one way. Strength still follows
  `layers.film_opacity`. The yellowed tint (L15) stays.

## Slide, not roll — user, 2026-12-10

> *"layer on/off animation: instead of rolling open/closed, can we have the (visible only) layer
> translated sideways as if pulled off/slid on as a whole sheet, not rolled"*

- **L17 — Switching a layer on slides the whole visible sheet in from the left; switching it off
  or deleting it pulls it out to the left.** Film tint, scratches and lines move together; only
  what the view shows moves (nothing slides in from beyond the right edge). The sheet's leading
  edge is a thin bright line casting a soft shadow on the map. The rolled tube is gone. Timing,
  easing and mid-way reversal are as L9 (`layers.roll_seconds`, 1.2 s). Supersedes L9's roll.

- **L18** (user, 2026-12-10: *"on/off effect, nearing off edge, rotate layer a bit
  counterclockwise for effect of pulling it left and down"*): as a sliding sheet nears the left
  edge it turns counterclockwise about its centre (up to 7 deg) and drops a little (up to 6% of
  the view height), both growing late (square of the distance slid), so it reads as pulled off
  towards the lower left; sliding on plays the same in reverse. The edge line and shadow turn
  with the sheet.

- **L19** (user, 2026-12-10: *"creatign new layer: sheet on effect for new layer"*): a new layer slides on as a sheet, like switching one on (L17/L18).
