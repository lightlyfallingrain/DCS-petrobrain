# HQ chart layers — behaviour alignment

DCS World video game add-on. Appended to, never overwritten: goal checks by `goal-aligner`,
plan checks by `plan-aligner`.

## Goal check — 2026-12-10

**Verdict:** CONCERNS

Three open assumptions would each, filled the obvious way, break a named expectation:
what a second "send" does (E5/E6), how a pushed layer reaches the page (E4), and what the chart
fit is checked against (E1). None needs the goal changed. Each needs one answer before Architect
picks.

### Why

The DCS F10 map *"shows too much and too little"*. The player wants what a crew had before digital
tools: a paper chart with transparent film sheets that HQ or the mission planner has already drawn
on. Each sheet holds a part of the situation. The crew lays sheets on or slides them off to build
an overall picture. Asking why once more: it is a **navigation aid** (user). The first sheet is
the player's own route, so that at low level he can match where he should be against the printed
chart. It also gives him knowledge in the form and amount HQ would actually hand over, which the
F10 map does not.

The shared coordinate library and the chart fit are the means. The sheet laid on the chart is
the product.

### Player expectations

- **E1** — Each waypoint circle sits over the point the route goes through, judged against the
  **printed chart features** the pilot navigates by (a road junction, a bridge, an airfield),
  within ~100 m (user: "~100 m is good enough"). This holds anywhere on the Syria chart, edges
  included, not only near the points the fit was made from.
- **E2** — The sheet shows the route **as the player edited it in Petrobrain**, not the `.miz`
  original (user). Waypoints are circles labelled **by number only**, joined by lines (user).
- **E3** — The sheet arrives **whole**. After "send", the route appears as a complete sheet
  sliding on, like any layer switched on (L17–L19). It does not build up stroke by stroke (user's
  call list: hidden, draw, make visible). *(the slide-on effect is derived)*
- **E4** — Once the player has pressed "send", the route is **there when he opens the chart**.
  That holds if the viewer was not open at the time, if he reloads, and on the tablet he flies
  with even when he pressed send on another screen. *(derived from the workflow: send happens on
  the briefing page before flight, and the chart is read in flight)*
- **E5** — After it arrives it is **an ordinary layer** (user): he can toggle it, slide it off,
  reorder it, draw on it, erase on it, rename it and bin it.
- **E6** — After a re-edit and a second "send", the chart shows **one current route**. Two
  overlapping routes, one of them stale, never appear. *(derived)*
- **E7** — Marks the player made himself, on his own layers or on the HQ sheet, are **never
  silently lost** because HQ sent something. *(derived from E5 and the film analogy: what the crew
  wrote on a sheet is theirs)*
- **E8** — A send that cannot be drawn correctly, such as a terrain not fitted yet (only Syria at
  first), the viewer not running, or coordinates off the chart, **says so on the briefing page**.
  It never draws the route in the wrong place. *(derived; the "sane values, always" rule)*
- **E9** — The numbers on the chart are **the same numbers the player sees for those waypoints on
  the briefing page** where he edited them. *(derived)*
- **E10** — An HQ sheet carries only what HQ could know. For this first caller that is trivially
  true, because it is the player's own plan. Later callers (enemy positions, friendly flights)
  get their content from MI's crew-available mission, never from `.miz` truth (root `CLAUDE.md`:
  author-only knowledge is filtered before it reaches the crew layer).

### Open assumptions

- **What a second send with the same layer name does.** Serves the why: the route is replaced so
  only one current route shows (E6), and the player's own marks are kept (E7), for example on his
  own layers or by asking before overwriting. Would not: always adding a new layer (breaks E6).
  Would not either: silently replacing the whole layer, player's ink included (breaks E7).
- **How the page receives a pushed layer.** Serves the why: the server holds the HQ sheets for
  each terrain, and any page that opens or reloads picks them up (E4). Would not: a one-shot
  event that only an already-open tab receives and then keeps in its own `sessionStorage`. That is
  the obvious extension of today's per-tab drawing store, and it breaks E4. The natural reverse
  case also needs deciding: a sheet the player has binned should not reappear on his next reload.
- **What the chart fit is checked against.** Serves the why: hold-out checks that include **DCS
  terrain features at known DCS x/z**, such as runway ends or a bridge, compared with where the
  chart prints them (E1). Would not: fitting to the printed graticule and MGRS grid and checking
  only against more graticule intersections. That check shares any offset between the scanned
  chart and the DCS terrain (datum, scan registration) and would report success while every
  waypoint sits beside the feature it belongs on. The project has already had one provisional
  registration with ~5.5 km error (`world-model/src/raster/registration.py`, sheet aa).
- **Axis naming.** The user said "DCS x,y". MI's `RoutePoint`/`CompactRoutePoint` carry `.miz`
  `x`/`y`, which are world x/z. Serves the why: the API names its axes once, the way MI already
  holds them. Would not: an unstated mapping. A swapped axis is caught on first sight, so this is
  low risk.
- **Where in the stack the sheet arrives.** The obvious filling is "on top, like a new layer"
  (L7/L19). Then lines the player draws next go onto the HQ sheet (L4: the top-most layer that is
  on). That is consistent with "ordinary layer", but it interacts with the re-send question above.
- **Circle and text size: chart metres or screen pixels.** The film analogy (ink on film) says
  chart-anchored, like existing strokes. This is the caller's choice ("up to API user"), and the
  API only has to allow it.
- **Waypoint numbering origin.** `.miz` WP 0 is the start point. Whether the chart shows "0", and
  whether numbers shift when the player inserts a waypoint, follows E9 (whatever the briefing page
  shows).

### Findings

1. **A second "send" has no answer that keeps both E6 and E7, unless it is designed for them.**
   — lens: Purpose / Crew sense
   - Assumption: re-send either adds a layer or replaces the layer by name.
   - In the sim: the plan is editable in MI (user), so a re-send after an edit is the normal case,
     not an edge case. A pushed sheet becomes an ordinary layer that the player may draw on (user).
   - The pilot would see either two routes on the chart, one stale, or his own pencil marks on the
     route sheet disappear when he re-sent.
   - Grounded in: explore notes round 2 ("edit flight plan", "after that it is just an ordinary
     layer"), and the same notes' "Still open" list.
   - Suggests: the user picks the re-send behaviour (question 1).

2. **Delivery to the page must survive "page not open" and "other device".** — lens: Purpose / the
   non-obvious case
   - Assumption: the page picks pushed layers up by poll or SSE and stores them like its own
     strokes.
   - In the sim: today's drawing lives in a per-tab `sessionStorage` bucket for each terrain
     (`drawing.js` `storageKey(terrainKey)`). "Send" is pressed on the briefing page before
     flight. The chart is read on a tablet in flight.
   - The pilot would see: he presses send at the desk, opens the chart on the tablet in the
     cockpit, and the route is not there.
   - Grounded in: explore notes (send from the briefing page; viewer storage is `sessionStorage`).
     The cross-device part is derived.
   - Suggests: confirm E4 with the user (question 2). The plan then holds HQ sheets server-side
     for each terrain.

3. **Accuracy has to be measured against the terrain, not only against the printed grid.** —
   lens: World truth
   - Assumption: a fit to graticule and grid intersections, checked on held-out intersections,
     proves ~100 m.
   - In the sim: the pilot compares the circle with printed roads and towns and with what he sees
     out of the window. If the chart's printed lat/lon disagrees with DCS's own `LOtoLL` (datum,
     or scan versus terrain registration), every waypoint is offset by the same amount, and a
     grid-only check cannot see it. *Whether DCS's Syria RasterCharts have such an offset is my
     own knowledge, unverified, so it is a question and not a fact.*
   - The pilot would see the circle a few hundred metres off the bridge the waypoint was placed on
     in the Mission Editor.
   - Grounded in: the user's ~100 m and "navigation aid"; project history of a registration off by
     ~5.5 km; the research note's warning that one affine may be off by a few hundred metres far
     from the fit points.
   - Suggests: the acceptance check for E1 includes known DCS features. That is a plan
     requirement, not a user question, and the user can confirm it cheaply in flight (question 3).

4. **The runtime path does not need lat/lon or MGRS at all, so the original question may still be
   open.** — lens: Purpose
   - The API takes DCS x/z (user), and the fit is chart px <-> DCS x/z. The shared library's
     lat/lon/MGRS is needed only to **build** the fit, by reading graticule labels into x/z. The
     user's first question was *"calculate a point on map to MGRS/lat lon"*. A "tap the chart, read
     MGRS" readout is not in the scope above.
   - Grounded in: explore notes "Origin" against round 2's answers.
   - Suggests: ask whether the readout belongs to this feature or later (question 4). The library
     is worth building either way, as a user direction.

5. **Vignette walked: mid-flight re-plan.** The player is at WP 3, a threat moves him, and he
   edits WP 4–6 on the briefing page from the tablet and presses send. He expects the chart's
   route sheet to change to the new route, with his own marks (an enemy position he pencilled on
   his own layer) still there, and the numbers matching the briefing page. That exercises E4, E6,
   E7 and E9 at once. It is the case to put on the flight card.

### Questions for the user

1. When you edit the plan and press "send" again: should the existing route sheet be replaced?
   If you have drawn on that sheet yourself, should your marks be kept, or would you only ever
   draw on your own sheets?
2. Should a sent route be there when you later open the chart on the tablet, or after a reload,
   even if the viewer was not open when you pressed send? And if you bin an HQ sheet, should it
   stay gone?
3. For checking accuracy: is "a waypoint placed on a recognisable feature in the Mission Editor
   lands on that feature on the chart, within ~100 m" the right test?
4. Is "tap a chart point, read its MGRS / lat-lon" part of this feature, or later?
5. Waypoint numbers: does the start point show as "0", as in the Mission Editor and F10 map?
6. Colour convention for HQ sheets as more arrive: own and friendly in red with enemy in blue (the
   Soviet chart habit), or the NATO way round? The first caller's choice sets it.
