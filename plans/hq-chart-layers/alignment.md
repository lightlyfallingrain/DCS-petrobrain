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
| E2 | Stage 3 API (generic polyline/circle/text, caller's content) | met — the actual route content is MI's to send, scoped out and tracked as [[MI-B10]], which names this split itself |
| E3 | Stage 3 (draft invisible to GET) + Stage 4 (`mergeSheets` adds a whole published sheet, slides on) | met |
| E4 | Stage 3 (disk-persisted `SheetStore`) + Stage 4 (poll by any tab/device, independent of send-time viewer state) | met |
| E5 | Stage 4 (arrived sheet is `{id, name, visible, strokes, hq}` — an ordinary layer; bin synced server-side) | met |
| E6 | superseded by the user (round 3: new sheet each send, player deletes the old one) — the plan builds the override, not the original E6 | met, superseded |
| E7 | Stage 3/4 (nothing is ever overwritten; U4 cross-device bin stops delivery only) for the normal case | met, with a gap — see Finding 1 |
| E8 | Stage 3 (every failure path is a 4xx, nothing stored/drawn on a bad batch) for the viewer's half | deferred → [[MI-B10]] ("A refusal from the viewer is shown on the briefing page and never ignored (E8)") |
| E9 | the caller's numbers, unchanged in transit (API never relabels) | deferred → [[MI-B10]] ("The numbers on the chart are the briefing page's numbers (goal check E9)") |
| E10 | already built, not reopened by this plan | deferred → [[MI-1.5]] (done; [[MI-B10]] cites it: "Only crew-available content is sent (E10, [[MI-1.5]])") |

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

## Plan check — 2026-12-11

**Verdict:** CONCERNS

Finding 1 above (published-sheet cap) is resolved (`c6061f03`: 429, never evicts). This check
covers the "Stage 2, revised (U10/U11): hybrid click calibration" amendment and U10-U18, which
replace the whole-mosaic fit (2b-2e) with a per-paper-sheet affine plus region polygons, driven by
a hybrid of automated detection and a bounded number of user clicks. Every open assumption the
goal check and the first plan check settled is carried forward correctly: U8's zone rule (forced
UTM zone each side of 36°E) is explicitly restated for the per-sheet teal held-out check; U9's
fitted TM shape (lon₀ ≈ 39.1°) is reused as the one value shared across sheets even though U9's
single-affine model is abandoned; "paper sheet" is a new, disambiguated term kept apart from the
HQ-sheet (`SheetStore`) and DDS-sheet (`chartfit_solve`) senses already in the codebase; the
runtime server stays Pillow-only and still never imports `dcs_coords`, so E4/E8's "it fails loudly
on the server, never silently" posture is unchanged. One gap, in how U18 was accepted, keeps this
from ALIGNED.

| expectation | stage | status |
|---|---|---|
| E1 | Stage 2.5 gate (U6/U7, unchanged bar) over the per-sheet model (Stages 2.1-2.4) | met |
| E2 | Stage 3 (unaffected by this amendment) | met |
| E3 | Stage 3/4 (unaffected) | met |
| E4 | Stage 3/4 (unaffected; the amendment's per-sheet fit is a separate server-side file, loaded at restart, U17) | met |
| E5 | Stage 4 (unaffected) | met |
| E6 | superseded by the user (unaffected) | met, superseded |
| E7 | Stage 3/4; prior Finding 1 gap now resolved (`c6061f03`) | met |
| E8 | reinforced by the amendment's own "no data" rule (a sheet with no usable lines is left out, an HQ mark there is refused as off-chart, never guessed) for the viewer's half; the caller-visible half is still the caller's | deferred → [[MI-B10]] |
| E9 | unaffected — the polyline split (region-edge crossing) adds a vertex to the *line*, never moves a waypoint circle or relabels a number | deferred → [[MI-B10]] |
| E10 | unaffected | deferred → [[MI-1.5]] |

### Findings

1. **U18 was accepted whole, but its own first clause has no stage that carries it out.** — lens:
   the non-obvious case
   - Assumption: "continue with map alignment" took U18's recommendation — "review the NDB homers
     first; if still short, yes" — as accepted in full, including the review step, not just its
     fallback number.
   - In the sim: `stage2-gate-run4-progress.md` already flagged three AIRPORT_HOMER/NDB crops
     (`homers_{a,b,c}.png`, including a "NDB ABYAD" box at Damascus) as "not yet reviewed" — exactly
     the candidates U18's recommendation points at. Stage 2.5's task list ("navaid-gate: the page
     shows a 3 km search ring per gate navaid... the user taps the printed symbol, and the residual
     is compared with the U6/U7 bar") names clicking and comparing, not reviewing those crops first.
   - The pilot sees nothing directly — this is tool-only — but if the homers would have supplied
     the missing candidates, the plan settles for U18's 10-navaid, 4-sheet floor when 12+ on more
     sheets was reachable, thinning exactly the "edges included, not only near the points the fit
     was made from" breadth E1 asks for, for no reason other than a skipped look at crops already
     captured.
   - Grounded in: plan.md's own U18 wording and `stage2-gate-run4-progress.md`'s "AIRPORT_HOMER
     (NDB) entries were not yet reviewed."
   - Suggests: Stage 2.5's task list names "review the AIRPORT_HOMER crops for qualifying NDB
     symbols" as a step that runs before any fallback to U18's 10-navaid floor, not after.

2. **A stale risk note, not a shipped gap.** The original (non-revised) "Risks & Unknowns" still
   says sheet seams come from "the 32m tier['s] 16 separately scanned sheets" and that "more than
   50 m is a reason for a continuity constraint" — written before gate run 4 found the real seams
   (~20-25 geographic paper sheets, jogs up to 1.5 km) and before the revised Stage 2 made the jog
   a measured, handled quantity via mandatory region-polygon splitting, not an open risk. Lens:
   World truth (documentation currency; nothing ships differently). Suggests: Stage 2.6 cleanup
   strikes or updates that bullet so a reader of the un-revised section is not told a different
   number than the one actually driving the design.

### Questions for the user

- If Stage 2.5's gate shows one paper sheet's navaids coherently off while the others pass, is
  that U1's "coherent offset" (apply the feature-anchored fix there) or a sign that sheet's own
  calibration is bad (re-click it)? The per-sheet structure makes this a new fork U1 did not
  anticipate when it was answered against a single whole-chart fit.

## Whole-plan check — 2026-12-11

**Verdict:** CONCERNS

Run because the Stage 2 fit has been revised twice since the plan was approved (U7/U8's
grid-square method, then U9's global projection, then this amendment's per-sheet model) and the
amendment changes shared structure (one fit per sheet, polylines split at seams) that Stages 3-4
were already built and reviewed against.

| amendment | earlier decision it touches | meaning changed? | finding |
|---|---|---|---|
| Per-sheet model (U10/U11) | U9 (global TM shape, lon₀≈39.1°) | partially — the single-affine model is dropped, but the fitted shape is explicitly reused as the one value shared by every sheet | no, carried forward in text |
| Per-sheet model | U8 (forced-zone UTM each side of 36°E) | no — the zone rule is explicitly restated for the per-sheet teal held-out check | no |
| U18 (10-navaid, 4-sheet floor) | U6 (≥12 features on ≥4 sheets, median/max bar) | yes, narrows the count/sheet-spread requirement conditionally; the median ≤100 m / max ≤200 m protection (what actually bounds a single waypoint's error) is untouched | **yes — Finding 1 above**: the review step gating that narrowing has no stage |
| U15 (hidden-prediction live click) | original Risks mitigation ("crops with the prediction marked") | yes — reverses it | no, explicitly justified by runs 1-3's "false pick that way" |
| U12 (clicks/results/fit never committed) | earlier Storage table ("committed") | yes — explicit, stated supersession | no |
| Region-polygon pieces + polyline split | Stage 3/4's `sheets.py` (built, reviewed, `158a0f43` test coverage) | adds a cross-cutting change to an already-shipped module; touches line geometry only, none of the `layer.hq`/`hqSeen`/bin co-moving fields Stage 4 established | no, self-flagged ("the one change that reaches outside the fit") |
| "Paper sheet" vocabulary | Stage 3/4's `Sheet`/`SheetStore`, and `chartfit_solve`'s `SHEET_PX`/`ControlPoint.sheet` | no — three senses of "sheet" now explicitly named apart | no |

### Checked against root `CLAUDE.md` "Sane values, always"

Not aircraft-control code, but the general sane-values invariant (non-finite rejected, every size
bounded, off-chart refused rather than clamped) is unchanged and, if anything, extended: the
amendment's "no data" sheets are refused as off-chart rather than guessed, the calibration API
reuses `math.isfinite`/`_reject_json_constants`, and a hard stop (60 clicks) reports to the user
instead of continuing to ask indefinitely — no demand in this amendment is uncapped.

### Findings

Same as Finding 1 and 2 under "Plan check — 2026-12-11" above; not repeated.

### Questions for the user

Same as "Plan check — 2026-12-11" above; not repeated.

## Plan check — 2026-12-14

**Verdict:** CONCERNS

Covers U20 corrections 4-6, U21 and U22 together (U21/U22 sit chronologically before the
corrections but are checked here as a batch, per the "two or more amendments" rule). This is also
the whole-plan check: the corrections replace the per-sheet affine's corner handling twice more
before landing on `tools/graticule.py`'s from-the-picture reader, and U21/U22 together changed
*what the acceptance check measures* and *who performs it*. U12's "never committed" and U17's
"restart to take effect" are unaffected and still hold. The cut-cell split and border-by-ticks
mechanisms are new but self-contained (confirmed by reading `chartfit.py`/`sheets.py`: a point
near a clip boundary resolves to exactly one piece, the same mechanism already reviewed for a
sheet seam) — no finding there.

| expectation | stage | status |
|---|---|---|
| E1 | Stage 2.5 per-cell graticule fit (U20 corrections 4-6) + navaid coarse check (U21) + Stage 5 desk check (U22) | contradicted, partially — see Findings 1-2 |
| E2 | Stage 3 (unaffected) | met |
| E3 | Stage 3/4 (unaffected) | met |
| E4 | Stage 3/4 (unaffected) | met |
| E5 | Stage 4 (unaffected) | met |
| E6 | superseded by the user (unaffected) | met, superseded |
| E7 | Stage 3/4 (unaffected) | met |
| E8 | viewer's half reinforced (a cell with no printed line, or a point a piece's own forward check rejects, is left out, never guessed — see Finding 3) | deferred → [[MI-B10]] for the caller-visible half |
| E9 | unaffected — a mark's number is still the caller's, untouched by which chart px a piece maps it to | deferred → [[MI-B10]] |
| E10 | unaffected | deferred → [[MI-1.5]] |

### Findings

1. **The acceptance check no longer measures against any feature E1 names, and nothing but the
   pipeline rewrite itself narrowed it there.** — lens: the non-obvious case / World truth
   - Assumption: "within ~100 m... judged against the printed chart features the pilot navigates
     by (a road junction, a bridge, an airfield)" (E1) is still what the Stage 5 desk check tests,
     now that U21 moved the accuracy claim onto the graticule.
   - In the sim: `fit_chart.py cmd_fit_points` (the function the repaired Stage 5 desk check
     actually reads, "Stage 2.6: clean-up and desk-check repair") writes only two kinds of
     acceptance point — `graticule` (whole-degree lat/lon crossings, invisible on the ground) and
     `navaid` (beacons, which U21 itself calls unreliable ground truth: *"the airport position and
     therefore runway locations are known to be not at their real positions"*). Neither is a road
     junction or a bridge. `world-model/tools/export_chart_control_features.py` still has a
     `road_junction` path and the `runway_end` path is explicitly `"not implemented"` in its own
     code — this script is reachable from nowhere in the final pipeline (grep across the repo:
     only `stage2-gate-report.md`, the superseded Stage 2 gate-run record, ever called it). The
     ROADMAP's own headline for this milestone still reads "gated on a DCS-feature check against
     runways, beacons and junctions" — a description of the original Stage 2 design, not of what
     Stage 2.5/2.6 actually ships.
   - The pilot would see: a route circle that sits exactly on the printed graticule crossing
     nearest it (because that is what was tested) but has never once been checked against the
     road junction or bridge he will actually use to judge it in the cockpit.
   - Grounded in: `plan.md`'s own E1 wording and U6 ("over at least 12 DCS features... runways,
     beacons and junctions"); `fit_chart.py`'s `cmd_fit_points` (reads only `graticule`/`navaid`);
     `export_chart_control_features.py`'s own `road_junction`/`runway_end` code; U21's own words on
     navaid/airfield unreliability, which never extended to junctions or bridges.
   - Suggests: either pick a handful of real road junctions (DCS road geometry is baked into the
     terrain mesh, unlike a navaid's database position, so it may not share the navaid/airfield
     inaccuracy U21 found) and add them to `cmd_fit_points`'s acceptance set before calling Stage 5
     done, or tell the user plainly that junctions/bridges were dropped and ask whether that is
     acceptable.

2. **The measured accuracy has a one-in-ten tail that is roughly double the "~100 m" the roadmap
   and E1 both state, and nothing surfaces that gap next to the claim.** — lens: Sane values /
   World truth
   - Assumption: "~100 m... anywhere on the chart, edges included" (E1) and the roadmap's "good to
     ~100 m" describe what was actually measured.
   - In the sim: `plan.md`'s own numbers (U20 correction 6): at the 17,270 printed minute ticks,
     median 55 m but **90% within 210 m**; at the half-degree lines the fit never fits to, 72 m
     typical and **90% within 280 m**. The "good" bar itself (`GOOD_P95_M = 150.0`) tolerates up to
     5% of a cell's own held-out stations exceeding 150 m and still calls the cell `good`. None of
     this gates what ships — all 136 cell parts are in the runtime fit regardless of verdict — so
     the 100 m claim is a median, not a bound, for roughly one point in ten.
   - The pilot would see: most waypoints land within ~100 m as promised, but is given no warning
     that around one in ten, including some inside chart interior (not just "edges"), can be off
     by up to ~210-280 m — double to nearly triple the stated figure — with no indication in the
     ROADMAP entry or the goal check's own E1 line that this is the actual, accepted shape of the
     claim rather than a provisional number awaiting a tighter fit.
   - Grounded in: `plan.md` "U20 correction 6" ("Every printed minute tick... median 1.7 px, about
     55 m; 90% within 6.5 px, about 210 m"; "half-degree lines inside the cells... 72 m typical and
     about 280 m for 90%"); `raster-chart-viewer/CLAUDE.md`'s own restatement of the same numbers;
     `ROADMAP/RC-4.md`'s headline bullet, unchanged ("...a Syria 32m chart-pixel <-> DCS x/z fit
     good to ~100 m").
   - Suggests: tell the user plainly — median 55 m, worst realistic case up to ~280 m at points the
     fit does not directly use — and ask whether that is "good enough" as delivered, or whether
     Stage 2.6/a follow-up should close the tail (e.g. the already-flagged uneven paper stretch,
     [[RC-B10]]) before this milestone is called done.

3. **Not a gap — disclosed and tested.** `ChartFit.px_to_xz` rejecting a result that does not map
   forward to where it came from (U20 correction 6, "The runtime lookup had a fault of its own")
   is exactly the "off-chart refused, never guessed" posture E8 and root `CLAUDE.md`'s sane-values
   rule ask for, applied to a failure mode (~1 in 200 points landing up to 1000 km away) this
   amendment itself found and closed. No finding.

4. **A desk-only acceptance (U22) and a narrowed acceptance-feature set (Finding 1) compound into
   a claim nothing can ever confirm.** — lens: Purpose, whole-plan interaction
   - Each is reasonable alone: U22 drops the in-sim flight check because the user has no way to
     judge a DCS circle's position against the ground in flight; the graticule/navaid-only
     acceptance set (Finding 1) followed from U21's finding that navaids and airfields are known
     DCS-inaccurate. Neither amendment, read on its own, looks wrong.
   - Together: there is now no step anywhere in this plan, flown or desk-bound, that checks a
     waypoint against a road junction or a bridge — the exact comparison E1 names as what the pilot
     will actually make. The desk check confirms the fit agrees with the chart's own graticule; it
     cannot confirm the fit agrees with a navigable feature, because no navigable feature is ever
     in the acceptance set any more. A design that was "test against real features, in flight" has
     become "test against the printed grid, at a desk" through two separately-justified steps, and
     the plan never revisited whether the destination is still "good enough" for a navigation aid.
   - Suggests: this is the same question as Findings 1 and 2, stated once as the interaction: ask
     the user whether "confirmed against the chart's own graticule, at a desk, with no feature
     check" is accepted as this milestone's final acceptance standard, now that it is visibly
     different from what Stage 5 originally promised ("a route sent... through Mission Editor
     waypoints placed on recognisable features... flown at low level").

### Checked against root `CLAUDE.md` "Sane values, always"

Not Petrovich/aircraft-control code (a desk chart tool). The general invariant — non-finite
rejected, every size bounded, an unreachable/off-chart point refused rather than guessed — holds
and is strengthened by this batch: the forward-check fix in Finding 3 above is a new instance of
exactly that rule, applied to a defect this batch found in its own prior work.

### Questions for the user

1. The acceptance check no longer touches a road junction or a bridge (Finding 1) — only the
   printed graticule and navaid beacons. Add a few real junctions to the acceptance set before
   calling this milestone done, or accept graticule + navaid as the final standard?
2. The measured accuracy is a median of 55 m with roughly one point in ten (up to all points away
   from a printed minute tick) landing 210-280 m off (Finding 2) — against the "~100 m" both the
   roadmap and the goal check state. Accept this as delivered, or hold for a tighter fit
   ([[RC-B10]]'s uneven-stretch correction, or otherwise)?
3. With U22's desk-only acceptance and Finding 1's narrowed feature set together (Finding 4), is
   "agrees with the chart's own graticule, judged at a desk" the right final bar for this
   milestone's "navigation aid" purpose, or does something else need to close the gap to a real,
   flyable check?

### Answers (user, 2026-12-14, U23)

1. and 3. The printed grid, judged at a desk, is the final standard. DCS's own roads were laid over
   the chart and the difference shown (typically 200 m, about 350 m over southern Lebanon); the
   user: *"do not do anything about the roads"*.
2. Accepted as delivered, including several marks about 1 km too far north along 33N: *"We can
   live with that, use as it is."*
