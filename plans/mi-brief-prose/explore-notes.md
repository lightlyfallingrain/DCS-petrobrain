# Explore notes: the brief's prose and what is relevant in a briefing

Started 2026-12-07, `/explore the prose section and what is relevant in briefing`. Builds on
`plans/mi-briefing-reading/explore-notes.md` (MI-7), whose target shape (Mission / Flight / Route
/ Support / Threat / Friendly operations / Bullseye) and rule "code reads facts, the model only
reshapes prose" still stand.

## Trigger

Mission `mi-24-syria-csar` (Syria, 2015-11-24, red, Mi-24P x2 callsign 53, files in
`win-mac-sync/from-windows/mission-files/mi-24-syria-csar/`). Its `description_text` is ~6 000
characters, mostly story (Major Shilov in his "kimba") and world news (Caliber cruise missiles, UK
approval, Charles de Gaulle), with the real tasking in a "COORDINATION AND SUPPORT" block and a
comms plan in "COMMAND, CONTROL AND COMMUNICATION". The MI-7 prose sections came out as:
- "Friendly operations" full of world news;
- the actual task (CSAR for the downed Su-24M crew) missing, the shoot-down filed under "Support";
- timings, NDBs and the controller dropped;
- "Task: CAS" (the group's editor setting) beside a CSAR sortie.

## Mock shown, user: "That is a good condensation."

```
Mission: CSAR. Su-24M (tail 83) crew ejected near Kepir at 10:24, over enemy
         territory. Find and pick them up, return, land on the helipad you took off from.
Flight:  Mi-24P x2, lead 53, AI wingman 14 (radio menu)
Times:   start-up 10:35, takeoff 10:45, ~60 min
Route:   Khmeimim Air Base -> 15°, 28.0 km -> WP1
Control: Volga (middle zone controller, to 75 km) 119.700 MHz, R-863 ch9
Threat:  terrorist groups; enemy-held areas marked on the map
Comms:   Baikal ATC 118.500 (ch10), wingman 119.700 (ch9)
NDBs:    Al Hanadi 414, Khmeimim OM 703 / MM 805, 25th SF field base 723,
         FAC Zveroboy 737, Syrian Army checkpoint 635 kHz
Friendly operations: (nothing for this sortie)
```

## User's answers (verbatim)

1. **Story:** *"Only story very relevant to task, like "Su-24M (tail 83) crew ejected near Kepir at
   10:24, over enemy territory. Find and pick them up, return, land on the helipad you took off
   from." I can read the full story from DCS briefing window, not needed here."*
2. **Comms plan and NDBs from the author's text:** *"do belong, own block"*.
3. **Author's text vs the mission file:** *"file over prose. Files are what DCS reads for layout and
   everything else."*
4. **Task:** *"from text, if available. Fall back to editor setting (options there are limited)."*

## New input from the DCS briefing screen

- **Allies flights.** DCS's briefing shows, for this mission:
  > *Mi-26 \* 1, Su-25 \* 2, Su-33 \* 2, Mi-8MTV2 \* 2, WingLoong-I \* 1*

  *"The Mi-8 flight is relevant to my flight, though that is not really said anywhere on the
  mission description. Allied (=friendly) flights is still important data."*

  From the file: the two Mi-8s are **two separate single-ship groups** (`0MI-8MTV2-21`,
  `0MI-8MTV2-252`, task Transport) that DCS lists together by type; a third, hidden late-activation
  Mi-8 (`MI-8MTV2-17-2`) is not in DCS's list. Both visible Mi-8s take off from our own base
  (36S YE 683 224). `-21`'s route passes our WP1 (37S BV 305 498 vs its 37S BV 291 498/306 500) and
  runs north to 37S BV 345 689; `-252` flies straight to 37S BV 345 689 (ETA +11 min), which looks
  like the pickup site near Kepir. So "relevant" here is visible in geometry: same departure field,
  route through our area, a shared destination.
- **Known threats.** *"DCS briefing lists 'known threats', this can be used for the coalition unit
  types listing."* (The coalition unit-types list is MI-7's `type_prior`.)
- **Route:** *"Route needs to become a standard navigation plan table"*.

## Mock 1 (artifact, https://claude.ai/artifact/Pk97KEb4XkgH7A8rGd9X7k), user's corrections (verbatim)

- Known threats with counts: *"hide counts, we're not supposed to know exact numbres."*
- Allied flights: *"can their mission be determined? from their mission/waypoint data, there should
  be some mention of what they do. Aircraft type alone is useless."*
- "You lead; wingman (tail 14) is AI, controlled from the radio menu": *"drop, not usefull this is
  the standard case."*
- Map legend lines: *"this is mostly information for Petrovich, not me."*
- Weather, departure, presets: *"one item per line for easy reading"*.

### What the file says each allied flight does (2026-12-07, this mission)

Group task plus waypoint actions (`route.points[*].task.params.tasks[*]`, `WrappedAction`s skipped):

| group | type ×n, callsign | file | reads as |
|---|---|---|---|
| Rotary-3 | Mi-26 ×1, 106 | Transport, one point, TakeOffParking | parked at Khmeimim |
| 0MI-8MTV2-21 | Mi-8MT ×1, 21 | Transport, 22-point loop north through our WP1 area to 37S BV 345 689 and back, Land at Khmeimim | search pattern |
| 0MI-8MTV2-252 | Mi-8MT ×1, 252 | Transport, `Follow` group 21, then `Land` at 37S BV 345 689 for 3 900 s | the rescue pickup |
| SU-35-23 | Su-33 ×2, 77 | CAP, `EngageTargets` Air, `Orbit` race-track 4 500 m near 36S YE 670 331 | air cover over the coast |
| SU-25-30 | Su-25 ×2, 30 | CAS, `EngageTargets` helos/ground/ships, `AttackGroup` → FSA infantry (blue, visible) near 36S YE 624 615 | strike on an enemy group |
| UAV-1 | WingLoong-I ×1, Enfield11 | `Orbit` race-track 6 000 m over 37S BV 298 521 (our WP1 area) | overwatch of the SAR area |

Not a flight but relevant: friendly ground group "PAN" (BTR-82A) at 37S BV 314 505, beside our WP1.

## Mock 2, order

User: *"move navigation plan after allied flights"*. Order now: Mission, Flight, Threat, Allied
flights, Navigation plan, Comms, NDBs, Weather, Take off and departure, Radio presets.

## Mock 3, user's corrections (2026-12-08, verbatim)

- Friendly ground group on the route ("BTR-82A group "PAN" beside WP1, 37S BV 314 505"): *"this is
  good addition"*.
- Weapon names: *"`B-8V20A, 20 x S-8OFP2` -> "20 x S-80FP2"; `2 x 9M120 Ataka (AT-9 Spiral-2)
  ATGM` -> "2 x 9M120 Ataka". Do similar for other weapon names."* (The DCS designation is
  S-8**O**FP2, letter O; kept as DCS spells it.) So: ordnance count and designation only; no pod
  name, NATO name, guidance or warhead descriptors.
- Radio presets: *"grid is fine"*.
- Nav plan: *"MGRS as last column"*.

## Known threats (2026-12-08)

DCS's briefing screen lists, for this mission:

```
MANPADS Stinger * 4
Insurgent AKM * 13
LUV Land Rover 109 * 1
Scout LC with DSHK 12.7mm * 10
Infantry M4 Georgia * 23
SPAAA LC with ZU-23 * 1
SPAAA ZSU-57-2 * 1
Truck KrAZ-6322 6x6 * 3
IFV BMP-2 * 1
```

User: *"But I do not like this list, I do not think we would know the threat so exactly, it breaks
my no-omniscience principle"*. So the brief does not copy DCS's list: no exact types and no
counts.

### Threat line: option B (user, 2026-12-08)

Three levels were shown: A = author's prose only; B = the categories that matter to a helicopter
("Insurgent infantry with MANPADS; technicals with heavy MGs and light AAA; some armour"), built
from Petrovich's own coarse classes (`type_prior`); C = DCS's list without counts.

1. *"yes B, believable intelligence data"*.
2. When the author's text says nothing about threats: *"B"*.
3. Exact types for Petrovich: *"for IFF purposes yes, but belief must not know there is one."* —
   the type set may inform identification of what he actually sees; it must never become a belief
   that such a unit exists.

### Short weapon names (user, 2026-12-08)

Rule: ordnance count and designation only. Edge cases confirmed: smoke rockets keep the colour
(*"yes, keep color"*, "20 x S-8TsM orange"); *"KMGU-2, 96 x PTAB-2.5KO" -> ok*; APU-68UM3 as
*"1 x S-24B" -> ok*; GUV pods as "GUV-8700, 12.7 + 2 x 7.62 mm MG" / "GUV-8700, AP-30 grenade
launcher" (*"GUV -> ok"*).

### An allied flight's target (user, 2026-12-08, verbatim)

> *"only if it is "known unit". Fixed targets like buildings, airfields, fixed SAM sites - yes.
> Non-fixed targets - if HQ knows about it, using the rules we laid out, but that are not built
> yet."*

So until the fog-of-war rules exist (MI-7's deferred Stage 8), an allied flight's attack order is
shown only when its target is fixed (static object, building, airfield, fixed SAM site); a mobile
target (here the Su-25s' FSA infantry group) is not named — the row says "CAS" only.

## Mock 6: briefing images beside the text (2026-12-08)

User: *"Make the page two-column. Left side the briefing text, right side images from miz file."*
Pending: Q1 (all allied flights or relevant only) and Q2 (ETA column) — *"I'll come back to
Q1,Q2"*.

The mission carries 5 briefing-window images for red (`pictureFileNameR` → `ResKey_ImageBriefing_
420..424` → `l10n/DEFAULT/mapResource` → `6-1ENG.png`, `M6-1ENG.png` … `M6-4ENG.png`) and 8
kneeboard pages (`KNEEBOARD/IMAGES/*.png`). They hold facts the text does not:
- `M6-1ENG`: route DP → WP-1 **009°/27** with ILS 109.10 MHz 179° — the author's course is
  magnetic (our true course is 015°, 28.0 km; Syria's variation is ~6° E).
- `M6-2ENG`: the **SAR area** box and the **Su-24 crash site**, over the territory colours.
- `M6-3ENG`: the **helicopter landing site** at Khmeimim, spot 43.
- `M6-4ENG`: a racetrack approach (100 km/h, 100 m, 15° bank).
- Kneeboard `PLN-M6-1`: the comms/NDB plan in Russian (same as the text).

### Images: `l10n/DEFAULT` only (user, 2026-12-08)

*"Now there's both english and russian language images. There's l10n/DEFAULT and l10n/RU
folders. Only use DEFAULT/."* So: the side's briefing images (`pictureFileNameR`/`B`, resolved
through `l10n/DEFAULT/mapResource`), nothing from `l10n/RU`, and not the `KNEEBOARD/IMAGES` pages
(not language-split; here partly Russian). Trigger-action pictures in `DEFAULT` (`ResKey_Action_*`:
"mission completed/FAILED", in-flight message pictures) are mid-mission events, not briefing, and
are left out.

## Mock 7, user's decisions (2026-12-08, verbatim)

- *"`Take off and departure` -> separate loadout (fuel and weapons) to it's own topic, place below
  'flight'"*.
- *"comms above nav plan."*
- *"In this mission Mi-8 flight #252 and #21 is really two units of same flight -> group them as
  single flight with Mission (rename 'doing' to 'mission') SAR."* (In the file, 252 has a `Follow`
  task on 21 — the link that makes them one flight.)
- *"Keep kneeboard images out, they are in the in cockpit kneeboard anyway"*.
- Courses: *"true courses, that's what's used in cockpit"*.
- Pointing to images: *"not pointing to images, that would require image inference. Do not do
  image inference."*
- Allied flights: *"relevent allied flights, not all. How to determine relevant is another
  question."*
- **The brief becomes a LAN page:** *"I like the artifact's style, it's easy to read and use. MI
  should serve this kind of briefing page on LAN, similar to how chart-viewer does currently."*
  (`raster-chart-viewer` serves `static/index.html` plus JSON endpoints from a stdlib
  `ThreadingHTTPServer`, port 7801; MI's service already runs a `ThreadingHTTPServer` on 7802.)

Section order now: Mission, Flight, Loadout, Threat, Allied flights, Comms, Navigation plan, NDBs,
Weather, Take off and departure, Radio presets; briefing images (`l10n/DEFAULT`) beside it.

## Relevant allied flights, and their mission label (user, 2026-12-08, verbatim)

Candidate tests and answers:
- Same departure base: *"same base may launch very different flights - no"*.
- Route through our route's area or the SAR area: *"yes, but with limitations. I'm not interested
  in friendly jets passing over at high alt. Friendlies low of operating in same area - yes."*
- A shared destination: *"yes"*.
- An order naming our flight (follow/escort us): *"yes and a flight (or ground units) that I need
  to follow or escort"* — i.e. also the reverse: our own group's follow/escort orders name it.

Mission label: *"that's DCS limitation, use editor task name"* — the Mi-8s print as "Transport",
not an inferred "SAR".

## Later: the pilot edits the brief, and edits come back as knowledge (user, 2026-12-08)

> *"Later stage will be user *editing* the data and those edits coming back to Petrobrain as
> knowledge that can be used. Take this into account when planning, though this is not yet to be
> implemented. For example, user might - edit loadout - edit navigation plan: add, edit, delete
> waypoints. -> automatic recalculation of nav data."*

Not built now; the plan must keep it possible: the page renders from structured data (not baked
text), nav-table numbers are computed from waypoints rather than stored, and an edited value has a
place to live that is distinct from what was read from the file.

## ETA column (user, 2026-12-08)

*"ETA column, keep it. It can be usefull especially when player editing is built."* Kept even when
the author's route times are leftovers (here WP1 ETA = takeoff time).

## Explore closed (2026-12-08)

User approved: merge `fix/briefing-give-up-timer` first, then this as its own milestone through
goal-aligner → architect (diagrams for review) → plan-aligner.

## Goal check answers (user, 2026-12-08, verbatim)

Questions from `alignment.md` (verdict CONCERNS):

- **Gap 2 (page filters, data does not):** *"yes."* Petrovich keeps every own-side flight as data;
  relevance is stored per flight and only the page filters on it.
- **Q1, threat categories from hidden enemy units:** *"no. In a war/conflict it is know what unit
  types, what weapon systems each side operates. Therefore "MANPADS; self-propelled AAA" is normal
  intelligence data, those are generally expected to be operating in enemy controlled territory.
  Where excatly, that is a different question and the later stage "does HQ know" answers that."*
  So the threat categories are built from **all** enemy units, hidden and late-activation
  included: knowing which weapon systems the enemy operates is ordinary intelligence. What stays
  hidden is *where* and *how many* (the fog-of-war stage).
- **Q2, Petrovich keeps all allied flights as data:** *"yes"*.
- **Q3, the Su-25s ~4 km from the pickup:** *"4km is close enough to cound them in. Let's say, if
  they operate within the player bubble range of expected palyer route/operation area, count them
  in."* Relevance radius = the player bubble range around the expected route / operation area.
- **Q4, the Wing Loong orbiting over WP1 at 6 000 m:** *"my "nothing high" is about transient high
  aircraft. If something is operating continuosly overhead, that gets in."* High-altitude cut
  applies only to transient passes; continuous operation overhead (orbit) counts.
- **Q5, time overlap:** *"not yet, keep all for now. Need to test."*
- On the 19 km gap to the pickup and the image-only SAR box: *"we are of course limited by the
  data that the miz file has ... this is why the later stage of editing the plan is important"*.
- Which mission the page shows: *"always show the current active mission"*.

## Open (asked 2026-12-07) — all answered above

- What makes a friendly flight relevant to the pilot — the geometry above, or something else?
- What DCS's "known threats" list shows for this mission, to pin which file groups it comes from.
- Columns of the standard navigation plan table.
