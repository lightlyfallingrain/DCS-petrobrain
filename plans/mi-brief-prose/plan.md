### Goal

Serve the pilot's condensed, relevance-filtered mission brief as a LAN page from the MI service
(same pattern as `raster-chart-viewer`), built from `MissionUnderstanding`'s existing `briefing_facts`/
`narrative`/`type_prior`/`territory` fields plus new code that derives: which other own-side flights
are relevant to show, a believable (no-omniscience) threat line, short weapon names, and the
mission's own briefing images.

Context: Petrobrain is a hobby add-on for the DCS World flight-simulation video game. Everything
below concerns a simulated mission file for a simulated Mi-24P crew; nothing here controls real
hardware.

### Effort against value

This plan is architecturally comparable to the class this role is told to flag (new geometry/
relevance rules, a new data-derivation layer, a new LAN surface) — I judged sonnet-level depth
sufficient because, as with the predecessor plan (`plans/mi-briefing-reading/plan.md`), every hard
*design* question is already answered verbatim in `explore-notes.md`/`alignment.md`'s "Goal check
answers": what counts as relevant, how the threat line reads, what a weapon name looks like, which
images to show. The work left here is translating those answers into modules and verifying the DCS
byte shapes they depend on (done directly below, same posture MI-7 used) — not open design. **If
review surfaces a relevance or geometry case the notes don't decide, that is the signal to re-run
this pass with an opus override**, not to resolve it here.

### Prior work check

`gq.sh`/`memory-search.py` (queried this pass) surface nothing beyond `explore-notes.md`/
`alignment.md` and the predecessor plan. MI-7 already ships `BriefingFacts.friendly_flights`
(callsign/type/count/frequency/route, **carried but never rendered**), `type_prior`
(per-coalition `op_class` categories, every group, every side, deliberately past every hidden/
late-activation marker), and `territory` — this plan's job is almost entirely to *render* and
*filter* data MI-7 already produces, plus a few genuinely new facts (images, short weapon names,
flight grouping, relevance, fixed-target naming).

### Verified directly against the real mission file (2026-12-08, this pass)

Checked against `mi-24-syria-csar/mission` and its zip layout (not dispatching `investigator` —
parsing the real file is more certain, same posture `miz/reader.py`'s own docstring and MI-7's
plan established):

- `mission.pictureFileNameR`/`pictureFileNameB`/`pictureFileNameN`/`pictureFileNameServer` each
  exist as arrays of `ResKey_ImageBriefing_<n>` strings — confirmed symmetric across sides (`R` has
  5 entries on this mission, `B` is an empty array, both present as keys). Resolved through
  `l10n/DEFAULT/mapResource` (a flat `ResKey -> filename` table, a new zip member, parsed with the
  same vendored Lua parser `miz/reader.py` already uses for `l10n/DEFAULT/dictionary`). The
  resolved files live at `l10n/DEFAULT/<filename>` in the zip (`l10n/DEFAULT/6-1ENG.png`,
  confirmed) — not at the zip root, not under `l10n/RU/`.
- A `Follow` task lives at `route.points[*].task.params.tasks[*]` with `id: "Follow"` and
  `params.groupId: <int>` naming the followed group's `Group.group_id` — confirmed on group 252's
  route (`groupId: 732`... the followed group's own id, not its name).
- `AttackGroup`/`EngageTargets` tasks carry `params.groupId: <int>` naming the target group, same
  shape. `Group.category` (`miz.tree.Group.category`, already parsed: `"helicopter"`/`"plane"`/
  `"vehicle"`/`"ship"`/`"static"`) is already present and gives a clean, already-parsed fixed/mobile
  test: `category == "static"` is fixed, anything else is not. **Known gap, not solved here**: an
  emplaced/non-moving SAM radar group is DCS category `"vehicle"`, not `"static"` — it would read as
  "mobile" under this test even though it never moves. Flagged in Risks, not guessed around.

A dated research note (`mission-interpreter/research/2026-12-08-pilot-brief-real-bytes.md`) records
all of the above plus the worked weapon-name/image examples from `explore-notes.md`, promoting them
out of the explore notes into this subproject's own `research/` — **Stage 0**, before any other
stage is reviewed as done.

### Affected Modules / Files

- `mission-interpreter/research/2026-12-08-pilot-brief-real-bytes.md` (new) — Stage 0.
- `mission-interpreter/src/miz/reader.py` — new `l10n/DEFAULT/mapResource` zip member parse;
  `RawMission.briefing_images` (new field) resolves `pictureFileName<R|B|N>` through it, keyed by
  coalition side letter (`"red"`→`R`, `"blue"`→`B`, `"neutrals"`→`N`), to `(res_key, filename)`
  pairs — never resolving or reading the image bytes themselves (that's the server's job, on
  demand, from the already-stored `.miz`). Stage 1.
- `mission-interpreter/src/miz/tree.py` — `RawMission.briefing_images: Mapping[str, tuple[str, ...]]`
  (side → ordered filenames). Stage 1.
- `mission-interpreter/src/filter/crew_available.py` — `CrewAvailableMission.briefing_images`: only
  the player's own side's entry survives (own-side-only, mirrors `kneeboard_images`'s existing
  unfiltered-but-side-scoped posture — a schema this project already filters by side). Stage 1.
- `mission-interpreter/src/filter/type_prior.py` — `CoalitionTypePrior.has_manpads: bool` (new
  field, U1 below): a small, hand-maintained keyword set over `Unit.type` strings (same posture as
  `_TYPE_TO_OP_CLASS`), computed alongside `categories`, never a position/count. Stage 2.
- `mission-interpreter/src/schema/threat_line.py` (new) — `build_threat_line(type_priors, own_side,
  narrative) -> str | None`: turns the enemy side(s)' `op_class` categories (+ `has_manpads`) into
  one believable-intelligence sentence ("Insurgent infantry with MANPADS; technicals with heavy MGs
  and light AAA; some armor"), falling back to `narrative.threat` (the author's own text) only when
  no enemy coalition has any categories at all. Stage 2.
- `mission-interpreter/src/filter/relevance.py` (new) — `PLAYER_BUBBLE_RADIUS_M` (copied literal,
  same posture as `type_prior`'s copied `op_class` table — see U2), point-to-polyline distance,
  `is_relevant_flight(flight, own_route, own_group_id) -> bool` implementing the four relevance
  tests (low-and-in-area with the continuous-overhead exception, shared destination, named in an
  order either direction). Stage 3.
- `mission-interpreter/src/schema/briefing_facts.py` — `_build_friendly_flights` folds a
  `Follow`-linked group into the group it follows (one `FriendlyFlight` for 21+252, count summed,
  `mission_label` taken from the lead group's `task`); `FriendlyFlight` gains `relevant: bool`
  (via `filter.relevance`) and `target_place_name: str | None` (via the new fixed-target test,
  world-model-named the same way `departure_field_name` already is — `None` when the flight's order
  has no target, or the target is not `category == "static"`). Stage 3/4.
- `mission-interpreter/src/miz/weapon_names.py` — new `short_weapon_name(clsid: str) -> str`:
  count + designation only, derived from the existing generated `WEAPON_NAMES[clsid]` string via a
  documented parse, with a small hand-curated override table for the shapes the parse can't carry
  (GUV pods) — scoped to the loadouts in the sample missions, same "copied subset" posture as
  `type_prior`. Falls back to the long name verbatim (never a guess) when parsing is not confident.
  Stage 5.
- `mission-interpreter/src/service/briefing_text.py` — `_loadout_items` switches to
  `short_weapon_name`; new page-JSON builder (see below). Stage 5/6.
- `mission-interpreter/src/service/pilot_brief_page.py` (new) — `build_pilot_brief_json(facts,
  narrative, type_prior, territory, threat_line, own_side) -> dict`: the one function that turns a
  stored `MissionUnderstanding` (plain JSON, same convention `briefing_text.py` already uses) into
  the page's JSON payload — filters `friendly_flights` to `relevant` ones for the page (data keeps
  all of them, per Finding 2), orders sections per the explore notes. Stage 6.
- `mission-interpreter/src/service/server.py` — new routes (below), static-file serving added
  (mirrors `raster_chart_viewer/server.py`'s `_serve_static`/content-type table exactly, not a new
  pattern). Stage 6.
- `mission-interpreter/static/index.html` (new directory + file) — the page itself, two-column
  (brief left, images right), built against the accepted mock's layout (artifact version 9; notes "Mock 6" onward). Stage 6.
- Tests across all of the above.

### Design Overview (diagrams)

**1. Data flow — from `.miz` to the LAN page**

```mermaid
flowchart TD
  M[".miz file (stored per mission key)"] --> U["understanding.json<br/>(MI-1..MI-7's existing output,<br/>already stored by the MI service)"]
  U --> FACTS["briefing_facts<br/>(dates, weather, loadout, nav,<br/>ALL friendly_flights, not filtered)"]
  U --> NARR["narrative<br/>(model's prose sections)"]
  U --> TP["type_prior<br/>(per-coalition op_class set<br/>+ has_manpads, new)"]
  U --> TERR["territory<br/>(filled areas + lines, legend-joined)"]
  FACTS --> REL["filter.relevance (new, Stage 3):<br/>per flight: low+in-area OR<br/>shared destination OR<br/>named in a Follow/Escort order<br/>(either direction)"]
  REL --> FACTS2["FriendlyFlight.relevant (new field)<br/>— stored on the DATA, every flight kept"]
  TP --> THREAT["schema.threat_line (new, Stage 2):<br/>enemy categories -> believable sentence<br/>(no counts, no exact types)"]
  M -. "pictureFileNameR/B + l10n/DEFAULT/mapResource" .-> IMG["miz.briefing_images (new, Stage 1):<br/>own-side image filenames, l10n/DEFAULT only"]
  FACTS2 --> PAGE["service.pilot_brief_page (new, Stage 6):<br/>builds the page JSON --<br/>filters friendly_flights to relevant,<br/>joins threat line, image list"]
  NARR --> PAGE
  THREAT --> PAGE
  TERR -. "not rendered to the page<br/>(Petrovich's data only, unchanged)" .-> NOWHERE["nowhere (page)"]
  PAGE --> HTTP["service.server: GET /brief/current<br/>+ GET /brief/<key>/images/<n>.png"]
  HTTP --> STATIC["static/index.html<br/>(two-column, raster-chart-viewer's<br/>static-serving pattern)"]
```

**2. Who owns what**

```mermaid
flowchart LR
  subgraph CODE["Deterministic code (facts, unchanged posture)"]
    FACTS["schema.briefing_facts<br/>(all friendly_flights, unfiltered)"]
    TP["filter.type_prior<br/>(op_class + has_manpads)"]
    IMG["miz.briefing_images"]
    WEAP["miz.weapon_names.short_weapon_name"]
  end
  subgraph NEWDERIVED["New derivation (still code, no model)"]
    REL["filter.relevance<br/>(relevant: bool, per flight)"]
    THREATL["schema.threat_line<br/>(categories -> sentence)"]
    GROUP["briefing_facts: Follow-grouping<br/>(21+252 -> one FriendlyFlight)"]
  end
  subgraph PAGE["service.pilot_brief_page (the one filter boundary)"]
    FILTER["filters friendly_flights<br/>to relevant==True<br/>for THIS page only"]
  end
  FACTS --> GROUP --> REL --> FACTS
  TP --> THREATL
  FACTS -->|"every flight, always"| FILTER
  THREATL --> FILTER
  IMG --> FILTER
  WEAP --> FILTER
  FILTER --> HTML["static/index.html (the pilot's view)"]
```

**3. Relevance test (the easiest place to get this wrong)**

```mermaid
flowchart TD
  F["a FriendlyFlight (not ownship)"] --> ORDER{"names our flight in a<br/>Follow/Escort order,<br/>or we name it in ours?"}
  ORDER -- yes --> YES["relevant = true"]
  ORDER -- no --> DEST{"final waypoint near a<br/>shared destination<br/>(our task's named place, or<br/>our final waypoint)?"}
  DEST -- yes --> YES
  DEST -- no --> ORBIT{"has an Orbit or attack-task waypoint<br/>within the player bubble<br/>of our route or destination?"}
  ORBIT -- yes --> YES2["relevant = true<br/>(operating in the area -- altitude ignored)"]
  ORBIT -- no --> LOWAREA{"any waypoint both<br/>below the altitude ceiling<br/>AND within the player bubble<br/>of our route?"}
  LOWAREA -- yes --> YES
  LOWAREA -- no --> NO["relevant = false<br/>(kept in data, not shown on the page)"]
```

### Implementation Plan

0. **Research note.** Write `mission-interpreter/research/2026-12-08-pilot-brief-real-bytes.md`
   capturing the verified-bytes section above (image fields, `mapResource` shape, `Follow`/
   `AttackGroup` task shape, `Group.category` values) against `mi-24-syria-csar`, cross-checked
   against `Mi-8-syria-resque-angels`/`mi-24-syria-flaming-aleppo` where those missions exercise
   the same fields (e.g. whether either has a non-empty blue-side `pictureFileNameB`). No code.

1. **Briefing images.** `miz/reader.py`: parse `l10n/DEFAULT/mapResource` (same vendored Lua parser,
   tolerant of absence — not every mission ships one); new `_resolve_briefing_images(mission,
   map_resource) -> Mapping[str, tuple[str, ...]]` reading `pictureFileNameR`/`B`/`N` into
   `RawMission.briefing_images` (side-letter keys `"R"`/`"B"`/`"N"`, ordered, resolved to filenames
   — `pictureFileNameServer` is never read, server-only content has no side). `filter/
   crew_available.py`: `CrewAvailableMission.briefing_images` carries only the entry for `own_side`'s
   letter (`{"red": "R", "blue": "B", "neutrals": "N"}`), `()` if `own_side` is `None` or that side
   has no images. **Does not read image bytes** — only filenames; the server (Stage 6) opens the
   stored `.miz` on demand per request. Tests: the real CSAR mission's 5 `R`-side filenames in
   order; an empty `B`-side array yields `()`; a mission with no `mapResource` member yields `()` for
   every side, not an error; `own_side=None` yields `()`.

2. **Threat line.** `filter/type_prior.py`: `CoalitionTypePrior.has_manpads: bool`, a small keyword
   set (`"stinger"`, `"manpad"`, case-insensitive substring over `Unit.type`) checked alongside the
   existing `op_class` walk — same deliberate past-every-hidden-marker exception this module already
   is, extended by one boolean, never a count or position (U1). New `schema/threat_line.py`: a fixed
   `op_class -> phrase` table (`OP_INFANTRY` -> `"infantry"`, `OP_ZU23`/`OP_SPAAG` -> `"light AAA"`/
   `"self-propelled AAA"` respectively, `OP_ARMORED` -> `"armor"`, `OP_TRUCK` -> `"technicals"`,
   everything else omitted — DEFAULT_OP_CLASS produces no phrase, not a guessed one); joins present
   phrases with `"; "`, prefixes `"<n>-capable "` wording only for `has_manpads` (e.g. "infantry
   with MANPADS"). Built from **every** enemy-side `CoalitionTypePrior` present (not filtered by
   visibility — explore notes' final answer: *"built from ALL enemy units, hidden and
   late-activation included... knowing which weapon systems the enemy operates is ordinary
   intelligence"*). Falls back to `narrative.threat` only when no enemy coalition yields any phrase
   at all (e.g. a mission with no opposing side's units at all — not expected on either sample, but
   not treated as an error). Never a count, never a position. Tests: the CSAR mission's own red-side
   categories (opposing side is "blue"/whatever the CSAR enemy is — resolve from the real file)
   produce the MANPADS/light-AAA/armor phrasing the mock used; Flaming Aleppo (every enemy unit
   hidden) still produces the same categories as if visible, proving the "ALL units" rule; a mission
   with an enemy side present but zero groups yields `None`, not an empty string.

3. **Relevance.** `filter/relevance.py`: `PLAYER_BUBBLE_RADIUS_M = 10000.0` (copied literal from
   `body-layer/src/perception/association.py`, pinned by a test against that literal — same posture
   `type_prior`'s `op_class` copy already set, module independence preserved, no import). A
   module-level `_LOW_ALTITUDE_CEILING_M = 800.0` (first cut, not copied from any body-layer
   constant — none exists to copy; based on `project_operating_altitude_envelope`'s own figure) —
   **flagged as U3 below**, since this is a genuine judgment call, not a translation of an existing
   value. `_point_to_polyline_distance`, then `is_relevant_flight(flight: FriendlyFlight, own_route:
   tuple[FriendlyWaypoint, ...], own_task_place: str | None, own_group_id: int, flight_group_id:
   int) -> bool`:
   - **named in an order, either direction**: `flight`'s own route carries a `Follow`/`Escort` task
     naming `own_group_id`, **or** ownship's own route carries one naming `flight_group_id` (reuses
     the same raw-task walk Stage 4's grouping already does — see below, not a second parser).
   - **shared destination**: the flight's final waypoint's place name matches `own_task_place`
     (world-model-resolved name of a place the author's task text names, e.g. "Kepir") or is within
     `PLAYER_BUBBLE_RADIUS_M` of ownship's own final waypoint.
   - **operating in the area**: any waypoint carrying an orbit/racetrack pattern **or an attack
     task** (`AttackGroup`, `AttackUnit`, `AttackMapObject`, `Bombing`, `BombingRunway`,
     `EngageTargetsInZone` — read from the waypoint's own task list, the same raw-task walk as the
     order test) lies within `PLAYER_BUBBLE_RADIUS_M` of any leg of `own_route` or of the shared
     destination — altitude not checked at all here (explore notes: *"If something is operating
     continuously overhead, that gets in"*; and for the Su-25s attacking ~4 km from the pickup:
     *"4km is close enough to cound them in. Let's say, if they operate within the player bubble
     range of expected palyer route/operation area, count them in."*). The altitude ceiling below
     applies only to plain transit legs. **Amended by the main loop 2026-12-08** — the first draft
     had orbit only, which dropped the Su-25s the user counted in.
   - **low and in area**: any waypoint both `altitude_m <= _LOW_ALTITUDE_CEILING_M` and within
     `PLAYER_BUBBLE_RADIUS_M` of any leg of `own_route`.
   `False` if none hold. Tests, against the real CSAR mission's worked table (explore notes): the
   Mi-8 pair (21+252) -> `True` (shared destination + low+in-area); Su-25 strike pair -> `True`
   (attack task within the bubble of the pickup, user 2026-12-08); Su-33 CAP, parked Mi-26 ->
   `False`; WingLoong UAV orbiting over WP1 at 6000 m -> `True` (operating-in-area test, not the
   altitude test); the hidden late-activation Mi-8 near the pickup never reaches
   this function at all (Stage 2's own-side/not-late-activation filter already excludes it, MI-7).

4. **Flight grouping and fixed-target naming.** `schema/briefing_facts._build_friendly_flights`:
   before building `FriendlyFlight`s, scan every own-side group's route for a `Follow` task
   (`route.points[*].task.params.tasks[*]` where `id == "Follow"`, `params.groupId`) naming another
   own-side group; a followed-by group folds into the group it follows (unit count summed across
   both groups' `len(group.units)`, `mission_label` taken from the **lead** group's `Group.task` —
   explore notes: *"that's a DCS limitation, use editor task name"*). `target_place_name`: for a
   flight whose route carries an `AttackGroup`/`EngageTargets` task, resolve `params.groupId` against
   a new `miz.tree.find_group_by_id(mission, group_id) -> Group | None` (scans every coalition,
   every category — reading only `category`, nothing position-bearing beyond what's already
   resolved for *our own* route) and names the target only when that group's `category == "static"`;
   otherwise `None` (mobile target -> page shows the task label only, per E9). Known gap: an
   emplaced-but-non-static SAM radar group (`category == "vehicle"`) is not caught by this test —
   named in Risks, not guessed around with a unit-type keyword list. Tests: CSAR's 21+252 become one
   `FriendlyFlight` (count 2, `mission_label == "Transport"`); the Su-25 pair's `AttackGroup` target
   (group 725, category confirmed from the real file) yields `target_place_name is None` (mobile);
   a synthetic fixture with a `category == "static"` target yields a resolved place name.

   **Friendly ground units on the route (E10; added by the main loop 2026-12-08 after the plan
   check found it missing).** User, mock 3: *"`Friendly ground: BTR-82A group "PAN" beside WP1, 37S
   BV 314 505` -> this is good addition"*. New `FriendlyGround` (group name, first unit's type and
   its display name where the shared type table has one, nearest own-route waypoint number,
   position, MGRS via the world-model's `describe_position` `mgrs` field, `relevant: bool`) and
   `BriefingFacts.friendly_ground: tuple[FriendlyGround, ...] = ()`, built from every own-side
   `vehicle`/`ship` group that MI-7's crew-available filter keeps (own side, not late activation —
   HQ knows its own units). `relevant` = the group's position lies within `PLAYER_BUBBLE_RADIUS_M`
   of any leg of the own route or of the shared destination (the same geometry helper Stage 3
   uses). Like flights: every group is kept as data, the page shows only `relevant` ones, as one
   line each — *"Friendly ground: <type> group "<name>" beside WP<n>, <MGRS>"*, no unit count
   (own units are known, but the mock line carried none and the count adds nothing for the pilot).
   Test: CSAR's "PAN" (BTR-82A, 37S BV 314 505) is relevant and names WP1; "SAA" (BTR-80 near
   36S YE 608 367, off-route) is kept but not relevant.

5. **Short weapon names.** `miz/weapon_names.short_weapon_name`: a documented regex over the
   existing generated long name (`"<pod> - <N> x UnGd Rkts, <cal> mm <designation> <descriptor...>"`
   -> `"<N> x <designation>"`, keeping a trailing colour word for smoke; `"<pod> (<N>x<missile>...
   ATGM...)"` -> `"<N> x <missile>"`), plus a small hand-curated override dict for GUV pods (not
   regex-shaped: `"GUV-8700, 12.7 + 2 x 7.62 mm MG"` / `"GUV-8700, AP-30 grenade launcher"`) and any
   other CLSID the regex can't carry confidently — falls back to the existing long
   `WEAPON_NAMES[clsid]` verbatim when neither the regex nor the override table produces a confident
   result (never a guessed short form). `service/briefing_text._loadout_items` calls
   `short_weapon_name` instead of `weapon_name`. Tests: every worked example from explore-notes
   mock 3 (`"B_8V20A_OFP2"` -> `"20 x S-8OFP2"`, the smoke variants keeping colour, KMGU-2 ->
   `"96 x PTAB-2.5KO"`, APU-68UM3 -> `"1 x S-24B"`, both GUV CLSIDs via the override table, the
   9M120 Ataka ATGM pod -> `"2 x 9M120 Ataka"`); an unmapped/un-parseable CLSID falls back to its
   long name, not an exception.

6. **The page itself.** `service/pilot_brief_page.build_pilot_brief_json`: reads a stored
   `understanding.json` (plain JSON dict, same convention `briefing_text.answers_from_understanding`
   already uses) and assembles:
   ```
   {mission_summary, flight, loadout (short names), threat (threat_line, Stage 2),
    allied_flights: [only relevant==True, each {callsign, type, count, mission_label,
                      target_place_name}],
    comms, nav_table (true bearings, MGRS last column), ndbs (from author text, own block),
    weather, departure, radio_presets,
    images: [{index, filename}]}  # bytes served separately, see below
   ```
   in the explore notes' own section order (Mission, Flight, Loadout, Threat, Allied flights, Comms,
   Navigation plan, NDBs, Weather, Take off and departure, Radio presets). **MGRS on the nav table**:
   `NavLeg` gains no new field — the leg's `to_place_name`'s resolved position already carries an
   `mgrs` key via `world_client.get_describe_position` (same call `_bullseye_name`/the legend join
   already make); `build_briefing_facts` (Stage 4 of the predecessor plan) is extended to also store
   each leg's MGRS string, **a small amendment to `NavLeg`** (`to_mgrs: str | None`), not a new
   lookup mechanism. `server.py` gains:
   - `GET /brief/current` — the most-recently-started mission key's page JSON (`RunManager`
     already timestamps `announce_mission_start`; "current" = the latest key seen, in-memory,
     reset on service restart — explore notes: *"always show the current active mission"*, no
     mission-switcher UI). `404` with a clear reason if no mission has ever started this process.
   - `GET /brief/<key>/images/<n>.png` — opens the stored `.miz` for `key` on demand, resolves the
     `n`-th filename from `CrewAvailableMission.briefing_images` (as stored on `understanding.json`'s
     `briefing_facts`... **actually**: images are not FACT data the model touches, so they are
     **not** added to `BriefingFacts`; instead `meta.json` (or a new small `images.json` alongside
     it, written once per key at `PUT /missions/{key}` time, same as `route.json`) stores the
     resolved own-side filename list, read back by this endpoint without re-parsing the whole
     `.miz`). Streams the PNG bytes straight from the zip member, `Content-Type: image/png`, `404`
     for an out-of-range `n` or an unknown `key`.
   - Static serving (`/`, `index.html`, etc.) added exactly as `raster_chart_viewer/server.py`'s
     `_serve_static`/`_guess_static_content_type` — same traversal-safety check
     (`candidate.relative_to(resolved_static_dir)`), same content-type table, not a new pattern.
   `static/index.html`: two-column layout (brief left, images right — the accepted mock's layout (artifact version 9; notes "Mock 6" onward)),
   plain JS `fetch('/brief/current')` + `fetch('/brief/<key>/images/<n>.png')`, no build step, no
   third-party JS framework (root `CLAUDE.md`: a new dependency is escalation-worthy). Tests:
   `build_pilot_brief_json` against the CSAR mission's stored reading reproduces the section order
   and the relevant-only allied-flight filter; `GET /brief/current` before any mission starts is
   `404`; after one `PUT /missions/{key}`, `GET /brief/current` returns that key's page once a
   reading exists (and a clear "not ready yet" shape before one does — reuse `RunManager.state_of`);
   an image request for an out-of-range index is `404`; the static-traversal test mirrors
   `raster_chart_viewer`'s own.

**Batches**: Stages 0–5 are pure deterministic code with no service change and batch together;
Stage 6 (the page/server) depends on all of them and is its own batch. Performance and Security run
once, after Stage 6, per root `CLAUDE.md`'s cadence rule.

### Co-moving Fields

No phase/mode state machine is introduced by this plan (the MI service's `RunState` is unchanged) —
step 6a's trigger does not fire; this section is intentionally omitted.

### Invariants

- **No omniscience** — `filter.relevance`/`threat_line`/`briefing_images` read only own-side and
  (for `type_prior`/threat categories, the one already-established exception) coarse enemy *type*
  information; no enemy position, count, or name crosses into the page. The fixed-target naming
  (Stage 4) reveals a static group's position only when it is a fixed site — the same posture the
  predecessor plan's fog-of-war note already names for fixed SAM sites ("early-warning flights pick
  them up").
- **Code owns facts; the page filters, the data doesn't** — `FriendlyFlight.relevant` is computed
  once and stored for every known own-side flight; `pilot_brief_page` is the *only* place that
  drops non-relevant flights, and only for this one page (alignment Finding 2, carried forward).
- **Module independence** — `PLAYER_BUBBLE_RADIUS_M` and `op_class`/`has_manpads` are copied
  literals with pinning tests against body-layer's own values, not imports; no new cross-subproject
  seam.
- **Sane values, always** — every new numeric boundary (`_LOW_ALTITUDE_CEILING_M`,
  `PLAYER_BUBBLE_RADIUS_M`) is a named, documented literal with a stated source; a malformed/
  non-finite waypoint coordinate or altitude is excluded from a relevance test rather than treated
  as "low" or "in area" by default, mirroring `schema.territory._finite_float`'s established pattern.
- **Edit seam kept open (E14)** — the page renders from `build_pilot_brief_json`'s read of stored
  JSON; nothing here bakes text. A future "pilot edits the nav plan" stage would recompute
  `NavLeg`/`FriendlyWaypoint` fields and re-derive relevance from the edited route, not patch
  rendered text — this plan adds no field that would block that (relevance/threat/images are all
  re-derivable from the same inputs a future editor would change).

### Risks & Unknowns

- **`_LOW_ALTITUDE_CEILING_M` (Stage 3) is a first cut, not a copied constant** — no body-layer
  constant exists for "low" in this sense (`HELI_SURFACE_AGL_MAX_M`/`FLOOR_AGL_M` are flight-control
  constants, not a relevance-filter concept); flagged as U3. It is also compared against whatever
  `RoutePoint.alt` already is, which is not guaranteed to be AGL (DCS editor altitudes may be
  ASL/BARO unless `alt_type == "RADIO"`). This plan does **not** convert ASL to AGL via a
  world-model elevation lookup (no such endpoint confirmed, and
  neither sample mission's relevance call actually turns on this distinction — the Su-25s at 4500 m
  and the Mi-8s near ground level are both unambiguous either way). A mission where this matters
  (a flight loitering at, say, 900 m ASL over high terrain) would misclassify; named here rather than
  guessed at. U3 below covers the ceiling value itself; this AGL/ASL gap is a separate, smaller risk
  the Implementer should re-flag if a future mission exercises it.
- **Fixed-target test (Stage 4) misses an emplaced-but-mobile-category SAM** — `category ==
  "static"` is the clean, already-parsed signal; a SAM group built as a `"vehicle"` that never
  actually moves is not caught. Not solved here (see Stage 4).
- **`has_manpads` (Stage 2) is a second keyword-level exception on top of `type_prior`'s existing
  one** — same risk class `type_prior`'s own Risks section already names for its copied table (an
  unmapped type silently contributes nothing), extended to a second, smaller table.
- **Short weapon names (Stage 5) are a regex over generated text, not a second generator pass** —
  a future `tools/generate_weapon_names.py` regeneration could reshape the long-name text in a way
  the regex no longer matches; the documented fallback (long name verbatim) keeps this a silent
  degradation, not a crash, but it is worth a note in `generate_weapon_names.py` for whoever next
  regenerates that table.
- **"Current mission" (Stage 6) is in-memory, lost on service restart** — same posture `RunManager`'s
  own in-flight state already accepts (module docstring: "runs in flight at a service restart are
  lost"); the pilot would see a 404 until the next `PUT /missions/{key}` re-announces a mission.

### Second-order effect

This is the first MI stage that reads `friendly_flights`/`type_prior` for anything other than
storage — a future identification/territory-aware consumer (named but not built in the predecessor
plan's "How far Petrovich's data travels") now has one worked example of deriving page-facing
behaviour from these fields without touching their shape, which narrows that future design space
rather than leaving it fully open.

### Decisions Requiring User Input

**Settled 2026-12-08 on the recommendations below.** User: *"when fix branch merges, go ahead and
implement MI-8 unless there's something critical to ask"*. None of U1–U4 was judged critical; all
four take the recommendation as written, and were shown to the user in the diagram artifact
(https://claude.ai/artifact/S6Q9q1Lh4RhdEs1eqT5Zr4) with "say if you disagree".

- **U1: `has_manpads` as a second keyword exception on `type_prior`, or accept the coarser
  "infantry" phrasing with no MANPADS distinction?** `op_class` buckets MANPAD teams under
  `OP_INFANTRY` (deliberate, per the predecessor plan's own U1) — recommend: add `has_manpads` as a
  small, separate boolean (not a new `op_class` value), since the mock the user accepted explicitly
  names MANPADS and the existing vocabulary can't express it otherwise; why: it's the smallest change
  that keeps the accepted mock's wording true without reopening `op_class`'s own settled scope.
- **U2: `PLAYER_BUBBLE_RADIUS_M`, copied as a literal (10000.0 m) with a pinning test, or imported
  at runtime somehow?** Recommend: copied literal, pinned — this is exactly `type_prior`'s own
  precedent (module independence, root `CLAUDE.md`), not a new call to make.
- **U3: the "low" altitude ceiling for the relevance test — what number, and ASL or AGL?**
  Recommend: 800 m, treated as whatever `RoutePoint.alt`/`FriendlyWaypoint.altitude_m` already is
  (no ASL->AGL conversion this pass — see Risks); why: no existing body-layer constant answers this
  for a *relevance* filter (as opposed to flight-control), and both sample missions' worked examples
  are unambiguous at this coarseness, so a more precise mechanism would be built against a case
  neither sample exercises.
- **U4: fixed-target naming test — accept the known `category == "static"` gap (misses an emplaced
  non-static SAM), or add a unit-type keyword list for "known fixed SAM types" alongside it?**
  Recommend: accept the gap for now (Stage 4's Risk) — a keyword list here would duplicate
  `type_prior`'s own category table for a case neither sample mission exercises.
