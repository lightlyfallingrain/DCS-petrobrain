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

## Open questions (to explore with the user)

- What a layer is, and what the player does with layers.
- How an instance is added, and how one is removed.
- The ruler's width on screen, and its engraving at different zooms.
- Whether tools still reset at reload, or keep with the drawing in session storage.
- Whether this changes the next stage, the marker snapping to the ruler edge.
