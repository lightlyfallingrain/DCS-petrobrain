# MI-B10 — "Send" the player's edited route to the chart viewer as an HQ sheet

- [x] **MI-B10 — When the player presses "send" on MI's briefing page, draw his edited flight plan
  on the raster chart viewer as an HQ sheet: waypoints as circles labelled by number (WP 0 is the
  start), joined by lines, through [[RC-4]]'s API.** #status/done #needs-flight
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

  **Done 2026-12-15** (`feature/mi-b10-draw-route`, merged `8daab112`;
  `plans/mi-b10-draw-route/`). Built as its own button, **"Draw on map"**, beside "Send to
  Petrovich" in the brief page's Navigation plan card (user, 2026-12-15: *"add button "draw on
  map"... add new draft layer, "FPL"... use black color... publish draft"*), not on Send itself.
  `POST /missions/{key}/draw-route` resolves the plan exactly as Send does (shared
  `_resolve_nav_request`), then `service.chart_route_sender` creates draft "FPL" on the viewer
  for the mission's 12-hex short key and theatre, adds marks, publishes; a failure after create
  deletes the draft; a viewer refusal reaches the page with its reason (E8). Marks: black circle
  r = 600 m per waypoint (user U2: *"use 300 m"*, then *"double the WP circle radius"* once the line was 256 m wide — 50 m was ~3 screen px at full zoom on the
  32 m/px chart) and one black line through them, both 256 m wide (first cut 64 m drew "very thin"; user, 2026-12-15: "256m") (the API's 512 m default buries
  the circles). Each press makes a new sheet (round 3). **Labels deferred to [[MI-B12]]** (user U1:
  *"later"*). Security: one low-risk finding (unbounded reply read, same as `waypoint_sender`)
  accepted by the user, (A).

  `#needs-flight` (desk check, no DCS): with the viewer running and the theatre fitted, press
  "Draw on map" and see the FPL layer on the Map tab. Fixtures cannot reach: the real viewer, a
  real fit, and how 600 m / 256 m look on the real chart.

  Next-milestone check: changes nothing downstream; MI-B12 (labels) is the only follow-on.
