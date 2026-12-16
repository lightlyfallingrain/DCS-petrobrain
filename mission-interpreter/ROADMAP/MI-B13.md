# MI-B13 — "Draw on map" for Allied operations: allied flights' routes and friendly ground

DCS World video game add-on (Mi-24P), single-player; nothing here touches real hardware.

- [x] **MI-B13 — A "Draw on map" button for the brief page's Allied operations: publish an "allied
  flights" HQ sheet (the listed flights' routes) and an "allied ground" sheet (1 km circles on the
  listed friendly ground groups), both in the own coalition's colour.**
  #status/done #needs-flight
  Filed 2026-12-15 from the user's request (verbatim in `plans/mi-b13-draw-allied/plan.md`).
  Builds on [[MI-B10]] (the nav plan's "Draw on map").

  **Done 2026-12-15** (`feature/mi-b13-draw-allied`, merged `7067776a`; `plans/mi-b13-draw-allied/`).
  One "Draw on map" button under the Allied operations card (U1) → `POST /missions/{key}/draw-allied`
  → "allied flights" (one line per listed flight's route, U2; single-point flights skipped) and
  "allied ground" (1 km circle per listed group), red/blue by own coalition, black when neutral or
  unknown (U3), pen 256 m; an empty layer is not created. Positions come from the stored reading,
  filtered as the page lists them; the section's text edits carry no positions, so they do not
  change the drawing.

  **Performance, security and the DoD report were skipped by the user's direction** (2026-12-15:
  *"just merge"*); Reviewer (self-review) APPROVED, full suite passed before merge.

  **2026-12-16 follow-up** (`feature/mi-allied-ground-clusters`, merged `b1f6f701`, no review by
  user direction *"merge"*): friendly ground groups within 3 km of each other (chained) are drawn as
  one circle covering all of them, its tag listing unique callsigns then unique classes — user:
  *"if allied ground circles overlap … just draw a larger circle to cover the area and then list
  the (unique) classes in the label box"*. 3 km, not strict 2 km overlap, because the user's WP0
  example (SA-11 SR/Tor ~2.3 km from a T-80 + SKP-11s) wanted one circle; a first cut.

  `#needs-flight` (desk check, no DCS): press it with the viewer up; see both layers in coalition
  colour on the Map tab.

