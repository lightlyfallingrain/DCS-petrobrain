# RC-2 — Chart tools, stage 1: freehand marker drawing on the 32m chart

- [ ] **RC-2 — A transparent drawing layer over the chart: freehand drawing with a red, blue or
  black marker the user picks, and a button that clears the drawing. 32m tier only.**
  #status/open
  Filed 2026-12-08 by user direction. Stage 1 of two; measuring is [[RC-3]]. Supporting the 64m
  tier is [[RC-B2]], and the hand-held instrument feel is [[RC-B3]].

  ## The request, in the user's words

  > *"I want to add drawing and measuring tools to the map viewer. Create roadmap item(s).*
  >
  > *Stage 1 - drawing:*
  > *\* transparent layer on top of map for drawing*
  > *\* free hand drawing on map*
  > *\* red, blue and black markers that user can select*
  > *\* button to clear drawing*
  >
  > *Stage 2 - measuring:*
  > *\* measurement tools*
  >    *\* distance*
  >    *\* bearing*
  >
  > *Support for 32km map \*only\* first, 64km later. Others not in scope.*
  >
  > *General guideline: Mi-24 is a pre-computer are aircraft. I'd like to bring that hand-held
  > tools feel, like simulated physical ruler, harppi, 360 degree compass rose. User could drag
  > them around and rotate. Silent Hunter III has that feel and I like it, I'm going for something
  > similar. First, though, get tools forwing, UI finesse is later."*

  "32km map" is read as the **32m tier**: the viewer's tier buttons are 32m and 64m, and there is
  no 32 km tier. "Others not in scope" is read as the 64m tier and any other tier, such as
  Mariana's unscaled tiles. Both readings are to be confirmed at plan time.

  **Why (inferred):** a grease pencil on the paper chart. The crew marks threats, routes and
  targets by hand, the way a pre-computer Mi-24 crew would. No Petrovich behaviour depends on it.

  ## Scope

  - A transparent layer over the OpenSeadragon view. **Strokes are anchored to the chart, not the
    screen**, so they move with the chart when it is panned and zoomed. A mark on a SAM site stays
    on the SAM site.
  - Freehand strokes in red, blue or black, picked by the user.
  - One button clears the drawing.
  - The drawing layer works on the **32m tier only**. On any other tier the tools are hidden or
    disabled.
  - Function first; the drawn look and the controls get their polish under [[RC-B3]].

  ## Open questions for plan time

  1. **Drawing versus panning.** On a tablet a one-finger drag already pans the chart. One
     possibility is a draw mode, entered by picking a marker. Another is a pen-only input.
  2. **Line width.** A real marker has a fixed physical width, so it would look thicker when
     zoomed in. A line that keeps the same width on screen would always look thin. Which feels
     right?
  3. **Does the drawing survive a page reload or a terrain switch?** It could be kept per terrain
     in the browser's own storage, or in nothing at all. It is never kept on the server: the
     service is LAN-only and holds no state today.
  4. **Is an eraser or undo needed**, or is "clear all" enough for the first cut?
