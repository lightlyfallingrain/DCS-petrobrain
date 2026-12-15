# MI-B10 — "Send" the player's edited route to the chart viewer as an HQ sheet

- [~] **MI-B10 — When the player presses "send" on MI's briefing page, draw his edited flight plan
  on the raster chart viewer as an HQ sheet: waypoints as circles labelled by number (WP 0 is the
  start), joined by lines, through [[RC-4]]'s API.** #status/in-progress (feature/mi-b10-draw-route)
  Filed 2026-12-10 from `plans/hq-chart-layers/plan.md`, which builds the viewer side and leaves
  this side out of scope.

  The user's words (`plans/hq-chart-layers/explore-notes.md`):

  > *"MI will get ability for user to edit flight plan. That will not modify the .miz file or the
  > flight plan in DCS, only Petrobrain will know of it. That I'd like drawn on a layer."*

  It waits on two things: a flight-plan editor on the briefing page, and the "send" button.
  Neither exists yet. When it is built:
  - The numbers on the chart are the briefing page's numbers (goal check E9).
  - Colour is MI's choice; the viewer only provides drawing support.
  - Each send makes a new sheet, and the player bins the old one (user, round 3).
  - The call is made from MI's server process. Coordinates are `.miz` `x`/`y` (north, east).
  - A refusal from the viewer is shown on the briefing page and never ignored (E8).
  - Only crew-available content is sent (E10, [[MI-1.5]]).

  Renumbered from MI-B9 on 2026-12-14, when the branch met `main`: that number had meanwhile been
  used there for the nav-recompute row cap.
