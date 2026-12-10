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

## Plan check — 2026-12-10

**Verdict:** CONCERNS

Every open assumption the goal check named is settled, and settled the way that serves the why —
including round 3's direct override of E6 (new sheet per send, not a replace), which the plan
carries consistently through its diagrams, stage text, test list and the co-moving-fields table
(no stray "on top" survives outside the superseded-recommendation box; U2 "to bottom" is applied
in both diagrams, the Stage 4 test list and the co-moving-fields table). One gap below keeps this
from ALIGNED.

| expectation | stage | status |
|---|---|---|
| E1 | Stage 2 (2c gate, >=12 DCS features over >=4 sheets, edges included, U6) + Stage 5 (flight check) | met |
| E2 | Stage 3 API (generic polyline/circle/text, caller's content) | met — the actual route content is MI's to send, scoped out and tracked as [[MI-B9]], which names this split itself |
| E3 | Stage 3 (draft invisible to GET) + Stage 4 (`mergeSheets` adds a whole published sheet, slides on) | met |
| E4 | Stage 3 (disk-persisted `SheetStore`) + Stage 4 (poll by any tab/device, independent of send-time viewer state) | met |
| E5 | Stage 4 (arrived sheet is `{id, name, visible, strokes, hq}` — an ordinary layer; bin synced server-side) | met |
| E6 | superseded by the user (round 3: new sheet each send, player deletes the old one) — the plan builds the override, not the original E6 | met, superseded |
| E7 | Stage 3/4 (nothing is ever overwritten; U4 cross-device bin stops delivery only) for the normal case | met, with a gap — see Finding 1 |
| E8 | Stage 3 (every failure path is a 4xx, nothing stored/drawn on a bad batch) for the viewer's half | deferred → [[MI-B9]] ("A refusal from the viewer is shown on the briefing page and never ignored (E8)") |
| E9 | the caller's numbers, unchanged in transit (API never relabels) | deferred → [[MI-B9]] ("The numbers on the chart are the briefing page's numbers (goal check E9)") |
| E10 | already built, not reopened by this plan | deferred → [[MI-1.5]] (done; [[MI-B9]] cites it: "Only crew-available content is sent (E10, [[MI-1.5]])") |

### Findings

1. **The published-sheet cap has no stated overflow behaviour, and either filling breaks an
   expectation this plan otherwise holds.** — lens: Sane values / the non-obvious case
   - Assumption: "Published (not binned) per terrain: at most 50" (Bounds table) is enforced
     somehow once a terrain's un-binned sheet count reaches it, the same way the draft cap is
     (429 `too many drafts`).
   - In the sim: nothing in Stage 3's route table, test list, or the sheet-lifecycle diagram says
     what happens at the 50th published-and-unbinned sheet for a terrain. Round 3's own model is
     "new sheet each send, player deletes the old one" — nothing is meant to disappear except by
     the player's own bin. If the cap is enforced by silently evicting the oldest published sheet,
     that is HQ removing a sheet the player never binned, which breaks E7 ("never silently lost")
     and the round-3 model it rests on. If instead a new `POST .../sheets` is rejected once the cap
     is hit, with no error path listed for it, that is a send that fails with nothing surfacing to
     the caller — the same shape E8 exists to prevent, just at creation instead of at marks.
   - The pilot would see either an HQ sheet he never binned vanish from the stack, or a "send"
     from the briefing page that silently does nothing once 50 old route sheets have piled up
     because he has not been binning them (the normal case the plan expects, since round 3 puts
     deletion on him, not on an automatic replace).
   - Grounded in: plan.md Bounds table (`Published (not binned) per terrain | at most 50`) against
     the sheet-lifecycle `stateDiagram-v2` and the Stage 3 route/test list, neither of which
     mentions this transition; `alignment.md`'s own E7 wording ("never silently lost").
   - Suggests: the plan states which way the cap resolves — most consistently with the user's own
     model, a 429 on `POST .../sheets` once the cap is hit, surfaced to the caller the same way as
     `terrain_not_fitted`, never a silent evict of a sheet the player did not bin.

### Questions for the user

- None beyond the six goal-check questions above, which the plan still carries as open for U1/U2
  confirmation-in-practice (U1's "coherent vs irregular offset" branch; U2 already answered). The
  published-cap gap (Finding 1) is a plan completeness issue, not a question only you can answer —
  recommend: reject the create with a 429 once the cap is hit, surfaced to the caller like
  `terrain_not_fitted`, and never auto-evict an unbinned sheet.
