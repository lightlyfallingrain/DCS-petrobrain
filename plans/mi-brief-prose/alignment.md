# The pilot's brief as a LAN page (MI-8) — behaviour alignment

Context: Petrobrain is a hobby add-on for the DCS World flight-simulation video game; everything here
concerns simulated game systems, nothing real.

## Goal check — 2026-12-08

**Verdict:** CONCERNS

Inputs (all read at `75a30eed`): `plans/mi-brief-prose/explore-notes.md` (the specification, user's
words verbatim), `mission-interpreter/ROADMAP/MI-8.md`, the MI-7 set
(`plans/mi-briefing-reading/explore-notes.md`, `alignment.md`, `plan.md`),
`mission-interpreter/src/filter/type_prior.py`, `service/briefing_text.py`, and the mission file
`win-mac-sync/from-windows/mission-files/mi-24-syria-csar/mission` (groups, hidden/late flags,
routes, presets, read with MI's own Lua reader).

### Why

Before and between sorties the pilot wants **one page he can read at a glance and fly from**: what
the job is, who flies it with what, what is out there, which friendlies he will meet, how to talk to
them, and the nav plan — and nothing else. The DCS briefing window already holds the story; what it
lacks is a **condensed, relevance-filtered, correctly-sourced** version of it.

Asked once more: why a *page* and why *filtered*? Because the MI-7 printout of a story-heavy CSAR
mission buried the real task under world news and missed timings, NDBs and the controller — the
pilot could not use it. The page is the crew's shared picture of the mission (MI-7's why), shown to
the pilot in a form he will actually use, on a LAN screen beside the sim, the way the chart viewer
already is. It is bounded by what his side would know at mission start, exactly as MI-7 was.

### Player expectations

- **E1** — The pilot opens a LAN page (same pattern as the chart viewer) and sees the brief in this
  order: Mission, Flight, Loadout, Threat, Allied flights, Comms, Navigation plan, NDBs, Weather,
  Take off and departure, Radio presets; the mission's own briefing images beside it. One item per
  line where the explore notes said so. (User, mock 7.)
- **E2** — **Mission** is one or two sentences of story *relevant to the task only* — on this
  mission, the Su-24M crew ejected near Kepir at 10:24 over enemy territory, find and pick them up,
  return, land where you took off. No world news, no narrative. The full story stays in the DCS
  briefing window. (User, answer 1.)
- **E3** — **Task** comes from the author's text when it states one, else from the editor setting.
  This is the one deliberate case of prose over file. (User, answer 4.)
- **E4** — **"File over prose"** everywhere else: where the mission file and the author's text both
  give a value (course, distance, frequency, channel, time), the brief shows the file's. Nav table
  courses are **true**, computed from the route, MGRS last column, ETA kept. (User, answer 3,
  mock 3, mock 7, ETA answer.)
- **E5** — Every number on the page is either read by code from the file or copied verbatim from
  the author's text; none is produced by the model. The comms plan and NDBs from the author's text
  stand in their own blocks. (User, answer 2; MI-7 E2 carried forward.) A model-condensed Mission
  line that carries a number (10:24, tail 83) carries only numbers present in the source text.
  `(derived)` for the verbatim check — a wrong frequency on the page is worse than none.
- **E6** — **Threat** reads as believable intelligence: categories that matter to a helicopter
  ("insurgent infantry with MANPADS; technicals with heavy MGs and light AAA; some armour"), **no
  exact types and no counts**, even when the author's text is silent. Never DCS's known-threats list
  copied. (User, option B, answers 1–2.)
- **E7** — The page holds nothing the player's side could not know: no hidden-on-map enemy units,
  no late-activation units, no enemy-side text or images, no positions of enemy or neutral units
  beyond the author's text. (MI-7 answers 2–4, carried forward; user's no-omniscience principle.)
- **E8** — **Allied flights**: only those relevant to *this* flight, each with callsign, type, count
  and its **editor task** as the mission label ("Transport", not an inferred "SAR"). Relevant =
  (a) low and operating in our route's area, not jets passing high; (b) a shared destination;
  (c) an order naming our flight (follow / escort us), or our own orders naming theirs. Groups
  linked by a follow order show as one flight. On this mission that yields the Mi-8 pair 21 + 252
  and nothing else. (User, relevance answers, mock 7.)
- **E9** — An allied flight's target is named only when it is **fixed** (building, airfield, fixed
  SAM site, static); a mobile target is not named until the fog-of-war rules exist — the row then
  says the task only. (User, verbatim.)
- **E10** — Own-side ground units on our route appear ("BTR-82A group PAN beside WP1, MGRS") —
  under MI-7's own-side rule (hidden-on-map: known; late activation: not there yet). (User, mock 3.)
- **E11** — Loadout reads as count and designation only ("20 x S-8OFP2", "2 x 9M120 Ataka",
  smoke keeps its colour, GUV pods as confirmed). (User, mock 3 and edge cases.)
- **E12** — Briefing images are the player side's own (`pictureFileNameR`/`B` for his coalition),
  from `l10n/DEFAULT` only, shown as pictures; nothing is read *from* them (no image inference), no
  kneeboard pages, no trigger-action pictures. (User, images and mock 7.)
- **E13** — Petrovich gets the unit-type set for identification only: it may help him identify what
  he actually sees; it never becomes a belief that such a unit exists. Likewise the Threat line is
  briefing knowledge for the crew, not a pre-placed contact. (User: *"for IFF purposes yes, but
  belief must not know there is one."*) The second sentence is `(derived)` from the first.
- **E14** — Nothing for editing is built, but nothing blocks it: the page renders from structured
  data, nav-table numbers are computed from waypoints (so adding or moving a waypoint recomputes
  course, distance, ETA, MGRS), and an edited value would have a place distinct from what was read
  from the file. (User, "Later" section.)

### Open assumptions

- **Which enemy units the Threat categories are built from** — serves the why: the `type_prior`
  *category vocabulary* applied to the enemy units the player's side could know of (visible, not
  late-activation — on this mission, exactly DCS's known-threats list); would not: rendering
  `type_prior` itself, which deliberately includes hidden and late-activation units. **Finding 1.**
- **Whether the relevance filter shapes the page or the data** — serves: the page shows relevant
  flights; the data (MI-7's `friendly_flights`, for Petrovich and for later use) keeps every known
  own-side flight, with relevance as a property; would not: one filtered list. **Finding 2.**
- **"Our area"** — serves: our route legs plus a corridor of a few km, and a named place in the
  task text (Kepir) where world-model resolves one; would not: only our waypoints (on this mission
  our route ends at WP1, ~19 km short of the Mi-8 landing point at 37S BV 345 689), nor the SAR box
  from image M6-2 (that would be image inference).
- **"Low"** — serves: the operating envelope (`project_operating_altitude_envelope`: 50–800 m AGL
  normal, >2 km ignore), AGL not BARO, over the part of the route in our area; would not: a BARO
  number compared against a fixed threshold anywhere on the route (the Su-25s take off at 29 m).
  `(derived)`
- **Time** — serves: a flight is relevant if it is in our area while we could be there (the Mi-8s
  pass WP1 ~7–8 min after start and the 252 sits at the pickup for 65 min); would not: ignoring time
  entirely. Probably harmless on most missions; noted so the planner says which.
- **"Shared destination"** — serves: the last landing/action point of their route near a place on
  our route or in our task; would not: same departure field (user: *"no"*).
- **Who condenses the comms/NDB blocks** — serves: code where the author's text is structured,
  else the model with every number checked verbatim against the source; would not: model output
  trusted as is (E5).
- **Author's text vs file when both give comms** — on this mission they agree (file R-863 presets
  [10]=119.7, [11]=118.5 = cockpit ch9, ch10, as the author wrote). Serves: file values in the
  presets block, author's comms plan as written in its own block; would not: silently "correcting"
  the author's channel numbers inside his comms block. Worth one line in the plan, no question.
- **Which mission the page shows, and when** — serves: the current mission's brief, with code-read
  facts shown as soon as they exist and model-condensed lines when ready; would not: the last brief
  MI happened to read, from a previous mission. `(derived)`
- **Edit seam** — serves: data model with a "read from file" layer and room for an "edited by
  pilot" layer, nav numbers as functions of waypoints; would not: building an edit store, forms or
  persistence now (the user said not yet).

### Findings

1. **Option B, filled the obvious way, puts hidden enemy units on the pilot's page** — lens:
   bounded knowledge
   - Assumption: explore notes describe B as *"built from Petrovich's own coarse classes
     (`type_prior`)"*. `filter/type_prior.py` walks every group *regardless of*
     `hidden`/`lateActivation` (module docstring, by design), and MI-7's plan states as an invariant
     that `type_prior` *"never reaches the player-facing brief (`service/briefing_text.py` has no
     code path that can read `type_prior`)"*.
   - In the sim: on this mission every enemy unit is visible (FSA, 0TR-1, 0TR-2 — exactly DCS's
     known-threats list, counts matching), so both readings print the same line and the mock could
     not show the difference. On **Flaming Aleppo every enemy unit is hidden** (MI-7 notes,
     finding 6), including Stingers and a ZSU-23-4.
   - The pilot would see, on Flaming Aleppo: "MANPADS; self-propelled AAA" in his brief — the
     author's hidden ambush, in category form. Contradicts **E7** and the user's MI-7 words on
     hidden enemy types: *"Do not bring this to the player facing briefing."*
   - Grounded in: the user's own words in both explore notes; the module's own docstring.
   - Suggests: B's *vocabulary* (Petrovich's coarse classes) over the *visible, not late* enemy
     units; when none are visible, the Threat line falls back to the author's text (and says nothing
     if he says nothing). The user approved B for this mission, where the two readings coincide, so
     only he can say which he meant → Question 1.

2. **A relevance filter on the data would take friendlies away from Petrovich** — lens: purpose /
   whose job
   - Assumption: the page "renders from structured data", and MI-7's `friendly_flights` is that
     data; the shortest path is to filter that list to the relevant flights.
   - In the sim: on this mission the filter keeps the Mi-8 pair and drops the Su-33 CAP, the Su-25s,
     the WingLoong and the parked Mi-26.
   - The pilot would see: nothing on the page — but Petrovich, whose job is contact identification,
     would lose own-side flights the user explicitly asked to *"bring the data in for later use"*
     (MI-7 U3), and the later editing stage could not promote a filtered-out flight back. Contradicts
     **E14** and MI-7's E5 (own units known, in the brief *where they matter* and in Petrovich's
     data).
   - Grounded in: MI-7 U3 verbatim; MI-7 E5.
   - Suggests: relevance is a property computed per flight; the page filters on it, the data does
     not.

3. **Vignette — the CAS flight that is striking the enemy near the pickup is filtered out** —
   lens: the non-obvious case
   - The Su-25 pair 30 has `AttackGroup` on FSA — the enemy group with the Stingers, ~4 km from the
     Mi-8's landing point at 37S BV 345 689. Its route goes to a point ~16 km from our WP1 at
     4 500 m. By the user's rules it is not low, not in our area, not a shared destination, and its
     target is mobile so it would not be named anyway (E9). Result: not on the page.
   - That follows the rules as stated and keeps E9's no-omniscience line (naming *why* it is
     relevant would reveal the enemy position). Recorded so the planner does not invent a fourth
     relevance test to "rescue" it; whether the pilot wants it is Question 3.

4. **Vignette — the WingLoong orbits over our WP1 at 6 000 m** — lens: purpose
   - The UAV's race-track starts ~2.4 km from WP1. The user's exclusion was *"friendly jets passing
     over at high alt"*; this is neither a jet nor passing. The obvious altitude cut drops it, which
     is probably right (nothing the pilot can do with it), but it is a reading → Question 4.

5. **The hidden late-activation Mi-8 at the pickup site must stay out** — lens: bounded knowledge
   - `MI-8MTV2-17-2` sits ~4 km from the pickup point, hidden and late activation. An "own-side
     helicopter at our destination" test would select it. MI-7's rule already excludes it (late →
     not there yet); recorded because this mission is the test case where the relevance tests and
     the activation rule meet. No question.

### Questions for the user

1. **Threat line on a mission where every enemy unit is hidden** (Flaming Aleppo): should the
   categories come only from enemy units your side could know of (visible, not late-activation),
   falling back to the author's text — or also from hidden ones? (Recommend: visible only; your
   MI-7 words were *"do not bring this to the player facing briefing"*.)
2. Allied flights not shown on the page: Petrovich keeps all of them as data for identification —
   correct? (Recommend: yes, MI-7 U3.)
3. The Su-25s are attacking the enemy group near the pickup, but from 4 500 m and 16 km from our
   WP1: leave them off the page, as your rules give? (Recommend: off.)
4. The WingLoong orbits over WP1 at 6 000 m: off the page like high jets? (Recommend: off.)
5. "Operating in the same area": should time count — a low friendly that is in our area only
   before we get there or after we leave? (Recommend: yes, overlap in time.)
