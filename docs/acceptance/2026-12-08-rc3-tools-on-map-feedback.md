# RC-3 feedback: tools on the map, not on a glass (2026-12-08)

Live test of `feature/rc3-chart-measuring` at `a453bea3` (end-handle rotation). The user's words:

> *"yellow circles behave as expected.*
>
> *The glass over map and tool on glass concept has to be abandoned. The UX does not work.*
> *-> no glass. Tools \*on the map\* and they stay fixed on the map. Viewport on the map moves and
> zooms, tool and map are fixed togher.*
> *-> there still needs to be a drawing layer (support having several layers)*
> *-> ruler: set to fixed 200 km length.*
> *-> there can be multiple instances of a tool on the map"*

## Reading

1. **End handles (U19) accepted.** Dragging a yellow circle rotates the ruler about the other end.
2. **The glass is abandoned** (reverses U13 and the "glass" half of U8). A tool is placed on the
   chart and stays at its chart position. Pan and zoom move and scale the tool with the chart,
   like the RC-2 marker strokes already do.
3. **Ruler: fixed 200 km long** on the chart. Its engraving no longer re-scales with zoom; the
   ruler itself grows and shrinks on screen.
4. **Several instances of a tool** may be on the chart (reverses "one of each", U6).
5. **The drawing layer stays, and several layers are wanted.** What a "layer" is to the user is
   still to be settled (see open questions).

## Answers (2026-12-08)

Asked: layers as a list you draw on, hide/show, Clear/Undo per layer; add by button press at view
centre, remove by dragging onto the button plus a clear-tools button; 200 km ruler scaling with
the map; whether tools survive reload. The user:

> *"1 - yes, this is the use. All tools on top, not per layer. Drawing to top most active layer
> only.*
> *2 - approved, the UI/UX will be refined later, but this is the general principle*
> *3 - we'll need different lenght rulers. Start with 200 km and tick every 20 km. no further
> logic. Needs visual testing first.*
> *4 - survive*
>
> *Mouse right click selects hand tool."*

- **Layers:** a layer list in the toolbar; each layer can be hidden or shown; Clear and Undo act
  on one layer. Tools are not on any layer; they are always drawn above all layers. Strokes go to
  the **top-most active layer only** (reading: the selected layer; to confirm at test).
- **Instances:** each tool-button press adds one at the view centre; drag one onto its button to
  remove it; a clear-tools button removes all. General principle; the UI is refined later.
- **Ruler:** 200 km, a tick every 20 km, nothing more. Rulers of other lengths come later. Its
  look needs visual testing first.
- **Reload:** tools survive, as the drawing does.
- **Right mouse click selects the hand (pan) tool.**

## Open questions (as first asked)

- What a layer is, and what the player does with layers.
- How an instance is added, and how one is removed.
- The ruler's width on screen, and its engraving at different zooms.
- Whether tools still reset at reload, or keep with the drawing in session storage.
- Whether this changes the next stage, the marker snapping to the ruler edge.

## Live test of the chart-anchored build (2026-12-08)

> *"The yellow 'drag here' cirles stay fixed size on screen -> must scale with zoom, they are part
> of the ruler."*

C6's screen-px floor on the handle size is removed; the circles are sized in chart px and scale
with the ruler.

## Touchpad (2026-12-09)

> *"two finger scroll gesture (mac touchpad) must pan the map, not zoom"*

Reading: on a Mac touchpad, a two-finger scroll pans the chart in both axes; a pinch still zooms
(the browser reports a pinch as a wheel event with `ctrlKey` set). A mouse wheel keeps zooming.
Telling a touchpad scroll from a mouse wheel is a browser heuristic, not a flag the browser
gives, so a misread is possible on some mice; to check live.

## Default ruler (2026-12-09)

> *"let's set a default ruler for now: length 10 km, minor tick every 500m, major tick every 1 km"*

Plan U26, replacing U21's 200 km / 20 km.

## Tools config file (2026-12-09)

> *"we need a config file for the tools*
> *\* rulers:*
> *   \* lenght*
> *   \* major tick interval*
> *   \* minor tick interval*
> *   \* just pick the first configured ruler until support for many exist*
> *\* no others yet"*

Reading: a JSON file the user edits, listing rulers (length, major and minor tick intervals, in
km); the viewer uses the first entry. Only rulers for now.

## Numbers (2026-12-09)

> *"draw numbers at major ticks"*

km from the 0 end at each major tick, scaling with the ruler; not drawn when smaller than 6 px on
screen.
