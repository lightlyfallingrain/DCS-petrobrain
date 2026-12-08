### Goal

Rework how the Mission Interpreter reads a DCS mission so that the pilot's printed brief and
Petrovich's own mission data both come from the player's own side's knowledge only — code owns
every fact, the model only turns the author's own prose into the pilot's narrative shape, and
hidden/author-only information never leaks into either output except as a coarse, position-free
unit-type hint for identification.

Context: Petrobrain is a hobby add-on for the DCS World flight-simulation video game. Everything
below concerns a simulated mission file for a simulated Mi-24P crew; nothing here controls real
hardware.

### Effort against value

This plan touches eight modules across MI-1.5 through MI-6 and changes the schema twice
(`SCHEMA_VERSION` bump). That is a real cost, but it is paying down a defect already in production
(own-side hidden units reported as threats near the player's own home base) and replacing a
mechanism (`filter/threat_signals.py` → the model prompt) that both sample missions showed does not
work — the model cannot usefully answer "is that a real threat?" about something the pilot has no
way to check. The alternative (patch the symptom, leave the mechanism) would still produce
unanswerable console questions on the next mission. Proceeding as scoped below; Stage 1 alone pays
for most of the risk reduction and can ship on its own if the rest needs to wait.

**This plan's schema redesign (a new author-only-knowledge boundary with side-dependent rules,
plus a second schema version bump) is architecturally comparable to the "coordinate system design /
spatial storage schema" class this role is told to flag.** I judged the depth needed was within
reach at this effort level because the hard questions (what each DCS flag means, what the user
wants in each case) were already answered verbatim in `explore-notes.md`/`alignment.md` — the work
left was translation into modules, not open design. If the review round surfaces a case those notes
don't cover, that is the signal to re-run this pass with an opus override rather than resolve it here.

### Prior work check

`.claude/scripts/gq.sh` and `memory-search.py` (queried this pass) show nothing beyond what
`explore-notes.md`/`alignment.md` already carry — no prior plan or memory on this mechanism's
redesign. `mission-interpreter/research/2026-12-07-briefing-fields-real-bytes.md` (written this
pass) records the real-bytes fields this plan depends on (`unit.payload`, `unit.Radio`,
`unit.callsign`, `group.task`, `group.frequency`/`.modulation`, `mission.drawings.layers`) — checked
directly against Flaming Aleppo's `.miz` rather than dispatching `investigator`, since parsing the
real file is more certain than a secondhand source and this subproject's own convention
(`miz/reader.py`'s docstring) is exactly that: write the parser against a real sample. No unverified
DCS-internals claim remains open.

### Decisions, amended 2026-12-07 (user)

**U1 answered (user, verbatim): *"use the categories perception already uses"***. `filter/
type_prior.py`'s categories are body-layer's own `op_class` vocabulary (`perception.object_model.
ObjectTypeProfile.op_class`: `OP_ARMORED`, `OP_COMBATHELI`, `OP_GROUPSOMETHING`, `OP_HELI`,
`OP_INFANTRY`, `OP_JET`, `OP_LRSAM`, `OP_MRSAM`, `OP_PROPPLANE`, `OP_SHIP`, `OP_SPAAG`, `OP_SRSAM`,
`OP_TRANSPORTHELI`, `OP_TRUCK`, `OP_UNMANNED`, `OP_ZU23`), not the deleted `threat_signals.py`'s
own six-bucket scheme (armor/aaa/logistics/sam/infantry/unknown) extended with new ad hoc
categories. This also settles U1 differently than the plan's own stated recommendation below (kept
for the record, not acted on): no `manpad`/`technical`/`aa_light` split is added — body-layer's own
table already buckets dismounted MANPAD teams under `OP_INFANTRY` (same reasoning as its own
`"manpad"` keyword row: a MANPAD team is still a soldier, not its own class) and towed/emplaced
guns (ZU-23) under `OP_ZU23` distinct from self-propelled (`OP_SPAAG`) — exactly the separation
Flaming Aleppo's overlap table needed, already present in the existing vocabulary. **Module
independence holds**: mission-interpreter does not import body-layer. `filter/type_prior.py`
carries its own copy of the keyword→`op_class` table (the subset this subproject's own unit-type
strings need, not the full ~150-row table), with the same posture `miz/mission_key.py` already
established for a value both sides must agree on — see that module's own docstring: "every
subproject carries its own few lines... both sides' tests assert against one committed expected
value... so a drift in either implementation fails both, not just one." `tests/
test_filter_type_prior.py` pins a committed table of `(object_type, expected_op_class)` pairs
copied verbatim from `body-layer/src/perception/object_model.py`'s own rows (not a cross-subproject
import, a copied literal, same as `mission_key`'s copied hex constant) — a future change to either
side's table that isn't mirrored in the other fails this test, not silently.

**U2 answered (user, verbatim): *"as recommended"***. Confirms the plan's own Stage 6 scoping
(`Common` plus the own coalition's named layer, never the other side's) — no change to Stage 6.

**U3 answered (user, verbatim): *"prose for now. But bring the data in for later use. Bring also
other friendly flight's waypoint data (wp number, location, alt, speed, time, action at wp)."***
Support/friendly-operations stay prose in the printed brief (Stage 5/7 unchanged on that point —
U3's original recommendation stands for *rendering*), but each known own-side flight besides
ownship now gets a structured, carried (not rendered this pass) record: callsign, aircraft type,
unit count, frequency, and its route as waypoints (number, location, altitude, speed, time, action
at the waypoint) — see Stage 4's amendment below. "Known" is Stage 2's own-side rule (kept, not
late-activation), the same test Stage 2 already applies to any other own-side group. Confirmed
against real bytes in both sample missions (`mission-interpreter/research/
2026-12-07-briefing-fields-real-bytes.md`'s "Added 2026-12-07, second pass" section): `unit.
callsign` is `int | Mapping[str, Any] | None` (two real shapes, not one — Rescue Angels' flights
are bare integers, Flaming Aleppo's are a `{1,2,3,name}` NATO-callsign mapping); `group.frequency`/
`.modulation` exist per-group, independent of the player's own `unit.Radio` preset table; each
"2 x Mi-24 CAP" flight in the explore notes is in fact two separate single-aircraft groups, so
`count = len(group.units)`, not a parsed headcount.

**Bullseye, moved from Stage 5 to Stage 4 (main loop's flag, user: *"OK for the bullseye
amend"*).** `BriefingFacts` gains `bullseye_name`, read by code from `mission.coalition.<own_side>.
bullseye` (`{x, y}`, own coalition only — real-bytes-confirmed present on every side of both sample
missions, `research/2026-12-07-briefing-fields-real-bytes.md`) and named via the same world-model
place lookup `departure_field_name` already uses — never taken from the model's narrative.
`BriefingNarrative` (Stage 5) loses its `bullseye_name` field entirely; the model never touches
this value. A mission that never set a real bullseye (`{0, 0}`, Flaming Aleppo's case) resolves to
no nearby place and the line is omitted, same "no guessed value" posture as `departure_field_name`.

### Decisions, amended 2026-12-07 (second pass — territory carries the shapes)

**U5 answered (user, verbatim): *"carry the shapes, they are necessary"*** — in response to
`plan-aligner`'s Finding 2 (`plan-alignment.md`): the first pass's Stage 6 shipped
`territory_legend` as a flat `tuple[Tagged[str], ...]` of free-text captions with nothing
connecting a sentence back to a colour, a polygon, or a side — plan-aligner found this could not
satisfy E7 ("Petrovich holds labelled friendly/enemy/neutral territory... as the pilot labelled
them"), since a caption alone is not a labelled *area*. Stage 6's output changes from captions-only
to a typed `Territory` object: each filled area's outline (in DCS map coordinates), its fill
colour, and the pilot's legend answer for that colour, joined — plus territory-relevant lines (a
front line), carried uncaptioned since a line has no fill colour to ask a legend question about.

Checked directly against Flaming Aleppo's real drawing bytes (`mission-interpreter/research/
2026-12-07-briefing-fields-real-bytes.md`, "Added 2026-12-07, third pass") to decide how each
`primitiveType`/`polygonMode` stores geometry and how to carry or exclude each:

- **`Polygon` / `polygonMode: "free"`** — `points` is a dict of `{x, y}` offsets *relative to* the
  object's own `mapX`/`mapY` (confirmed: every hand-drawn fill in the sample starts its first point
  at `{0, 0}` and walks outward in metres from there). Absolute DCS map coordinate for each point =
  `(mapX + point.x, mapY + point.y)`, in order — carried as `FilledArea.outline`.
- **`Polygon` / `polygonMode: "rect"`** — no `points` at all; instead `width`, `height`, `angle`
  (degrees) around the centre `(mapX, mapY)`. Carried as the same `outline` shape (4 corners, computed
  from the half-extents rotated by `angle` then translated by `(mapX, mapY)`) so a consumer never
  branches on `polygonMode`. **Untested against a non-zero `angle`** — the one `rect` object in the
  sample has `angle: 0`; flagged in Risks.
- **`Polygon` / `polygonMode: "oval"`** — **excluded, not carried.** No `points`; an oval is a centre
  plus two radii (`r1`, `r2`) plus `angle` — a genuinely different primitive from a polygon outline,
  not just another point list. All three ovals in the sample carry `fillColorString` with alpha
  `0x00` (fully transparent — not a territory marker; more likely a decorative range-ring overlay),
  so nothing in either sample mission needs a filled oval. Approximating an ellipse into an outline
  polygon is a real design question (how many sample points, what resolution a consumer needs) that
  neither sample forces an answer to — deferred by name until a mission actually ships a filled
  oval, rather than guessed at now.
- **`Line`** — **carried, as territory-relevant, but uncaptioned.** `points` (same relative-offset
  shape as `free` polygons) plus `closed: bool`. The sample's two `Line` objects run the width of
  its territory map — this is the front line the explore notes name ("a front line (XXX)"). A
  `Line` object has no `fillColorString` at all (only an outline `colorString`), so Stage 6's legend
  question (which fires per distinct *fill* colour) never asks about it and has nothing to join it
  to — carried as a separate, uncaptioned `TerritoryLine`, never folded into `FilledArea`.
- **Filled-area selection, corrected**: only `Polygon` objects (`rect`/`free`), `visible: True`
  (Stage 6's existing scope filter, unchanged), whose `fillColorString`'s **alpha byte is non-zero**
  count as a filled area. The colour format is `RRGGBBAA` (alpha last), confirmed from the sample's
  own fills: the one large reference rectangle has `fillColorString: "0xff000000"` (red, alpha
  `0x00` — invisible, correctly excluded) while the three translucent territory fills read
  `"0xff000028"`/`"0x00800028"`/`"0xffff0028"` (red/green/yellow, alpha `0x28` — correctly
  included). **This corrects the plan's prior unstated assumption** that any present
  `fillColorString` means a filled area — the reference rectangle in this exact sample needed the
  alpha check to be excluded correctly, so the first-pass design would have surfaced one spurious
  "what does this area mean?" question with no visible fill behind it.

New types, `schema/territory.py` (new, Stage 6):

```
FilledArea:    outline: tuple[tuple[float, float], ...]  # absolute DCS map (x, y)
               fill_color: str                             # raw fillColorString, e.g. "0xff000028"
               legend: str | None                           # pilot's answer for this colour
TerritoryLine: points: tuple[tuple[float, float], ...]     # absolute DCS map (x, y)
               closed: bool
Territory:     areas: tuple[FilledArea, ...]
               lines: tuple[TerritoryLine, ...]
```

`RuntimeMissionUnderstanding.territory_legend: tuple[Tagged[str], ...]` becomes
`territory: Tagged[Territory]` — one tag for the whole object (same "no per-field granularity
needed" posture `BriefingNarrative` already uses, Stage 5). The join happens in
`player_intent/main.py`'s `interpret()`, after the console has collected every legend answer:
match each `FilledArea.fill_color` to the answer asked for that colour (Stage 6's question is
already asked once per distinct fill colour, so this is a lookup, not a new ambiguity); an area
whose colour was somehow never asked about gets `legend: None` rather than blocking the build. This
changes what travels to Petrovich's data, not what reaches the console (still one free-text
question per distinct fill colour) or the printed brief (still nothing — Finding 1's fix below
keeps that boundary).

### Affected Modules / Files

- `mission-interpreter/src/filter/threat_signals.py` — **deleted**. Its one deterministic
  lookup table (`_UNIT_TYPE_CATEGORY`) is **not** reused (see U1 amendment above — the replacement
  vocabulary is body-layer's own `op_class` set, copied, not this table); everything (`ThreatSignal`,
  `derive_threat_signals`, `_UNIT_TYPE_CATEGORY`) is retired with the mechanism it served.
- `mission-interpreter/src/world_enrich/enrich.py`, `schema.py` — `enrich_threat_signals`/
  `EnrichedThreatSignal` removed (Stage 1); no replacement — the type prior (Stage 3) never calls
  world-model at all (it carries no position to resolve).
- `mission-interpreter/src/synth/prompts.py` — drops `threat_signals` entirely (Stage 1); later
  narrowed to the own-side-only briefing text (Stage 5) and restructured to produce the narrative
  sections instead of free `purpose`/`task`/`known_threats` (Stage 5).
- `mission-interpreter/src/synth/synthesize.py` — mirrors `prompts.py`'s signature changes; drops
  `_parse_tagged_threat`; gains the narrative-section parse (Stage 5).
- `mission-interpreter/src/schema/understanding.py` — `Threat`/`known_threats` removed (Stage 1);
  `purpose`/`task` replaced by one `Tagged[BriefingNarrative]` field (Stage 5); new
  `briefing_facts: Tagged[BriefingFacts]` field (Stage 4); new `type_prior: tuple[Tagged[
  CoalitionTypePrior], ...]` field (Stage 3). `SCHEMA_VERSION` → 2.
- `mission-interpreter/src/schema/build.py` — new `find_ownship_side(mission) -> str | None` (Stage
  2); `_build_ownship`/callers updated to use it.
- `mission-interpreter/src/filter/crew_available.py` — `_is_crew_available` becomes side-dependent
  (Stage 2): own side keeps a group unless `late_activation`; every other side keeps nothing (until
  the fog-of-war stage). `CrewAvailableMission` narrows accordingly — this changes what
  `world_enrich.enrich_mission`/`schema.build._build_important_locations` see, in the direction the
  fog-of-war rule requires (visible enemy groups no longer become "important locations").
- `mission-interpreter/src/miz/tree.py` (amended, Stage 4) — new `Coalition.bullseye: tuple[float,
  float] | None` field (own-side bullseye amendment, moved from Stage 5); new `Unit.callsign:
  int | Mapping[str, Any] | None` field (U3; real-bytes-confirmed two shapes, see the research
  note); new `Group.task: str`, `Group.frequency: float | None`, `Group.modulation: int | None`
  fields (U3 + the already-planned `task` field, same amendment site).
- `mission-interpreter/src/miz/reader.py` — `_parse_coalition`/`_parse_unit`/`_parse_group` updated
  to populate the four new fields above.
- `mission-interpreter/src/filter/type_prior.py` (new, Stage 3) — walks every group on every side,
  every visibility flag, no filtering at all; emits one `CoalitionTypePrior` per side (a coarsened
  type-category set, never a position/count/name). **Amended (U1): categories are body-layer's own
  `op_class` vocabulary, copied (not the deleted `_UNIT_TYPE_CATEGORY` table)** — see the Decisions
  amendment above for the full account and the sharing mechanism.
- `mission-interpreter/src/schema/briefing_facts.py` (new, Stage 4) — `BriefingFacts`: date/time
  (ISO), side/flight/task, weather (converted units, from-bearing wind only), departure field name,
  **bullseye name (amended, moved from Stage 5)**, loadout, own-aircraft radio presets, nav table
  (true courses), **`friendly_flights: tuple[FriendlyFlight, ...]` (new, U3) — callsign, type,
  count, frequency, and route waypoints for every other known own-side flight, carried but not
  rendered this pass**. All FACT, all code, no model call.
- `mission-interpreter/src/player_intent/questions.py` — drops the `known_threats` confidence
  question (Stage 1); gains the map-legend question (Stage 6), one per distinct visible fill
  colour in scope with non-zero fill alpha (amended — see the territory-geometry decision above).
- `mission-interpreter/src/player_intent/main.py` — `interpret()` resolves the own side once and
  threads it through; drops the threat-signal calls (Stage 1); gains the geometry/legend-answer
  join that builds `Territory` after the console finishes (Stage 6, amended).
- `mission-interpreter/src/schema/territory.py` (new, Stage 6, amended) — `FilledArea`,
  `TerritoryLine`, `Territory` dataclasses and the pure-geometry extraction from
  `mission.drawings.layers`' raw dicts (rect corners, free-polygon absolute points, line points;
  excludes `oval`) — see the territory-geometry decision above for the full account.
- `mission-interpreter/src/runtime/compact.py`, `compile.py` — drop `expected_threats`/
  `_reconcile_threats` (Stage 1); carry `briefing_facts`/`type_prior` straight through, untouched —
  no reconciliation needed, nothing in `player_intent` answers them (Stage 3/4).
- `mission-interpreter/src/service/briefing_text.py` — **replaced** (Stage 7) with a fixed-template
  renderer that knows the explore-notes' own section order, not a generic dict walk.
- Tests across all of the above; `tests/test_filter_threat_signals.py` deleted, replaced by
  `tests/test_filter_type_prior.py`.

### Design Overview (diagrams)

**1. Data flow — the whole pipeline, model vs. code boundary**

```mermaid
flowchart TD
  M[".miz file"] --> R["miz.reader: parse<br/>(deterministic)"]
  R --> OS{"schema.build.find_ownship_side:<br/>which coalition is the player's?"}
  OS --> CK["filter.crew_available (Stage 2):<br/>own side, not late-activation<br/>→ CrewAvailableMission<br/>(position-bearing, own side only)"]
  OS --> TP["filter.type_prior (Stage 3):<br/>every side, every group,<br/>hidden or not<br/>→ CoalitionTypePrior"]
  CK --> ENR["world_enrich: world-model lookups<br/>(route waypoints, named locations)"]
  ENR --> BF["schema.briefing_facts (Stage 4):<br/>date/time, weather, loadout,<br/>radios, departure field, bullseye name,<br/>nav table, friendly_flights (U3, not rendered)<br/>— all FACT, no model"]
  R --> OWNTEXT["own side's situation + task text only<br/>(Stage 2's side resolution)"]
  OWNTEXT --> NARR["synth (Stage 5): model turns prose<br/>into the brief's narrative sections<br/>— never invents a number"]
  R --> DRAW["drawings.layers: Common +<br/>own coalition, visible only"]
  DRAW --> LEGQ["player_intent.questions (Stage 6):<br/>'what does this colour mean?'"]
  DRAW --> GEOM["schema.territory (Stage 6):<br/>filled-area outlines + lines<br/>(rect/free only, oval excluded)"]
  LEGQ -. pilot's answer .-> PDATA
  GEOM --> PDATA
  BF --> BRIEF["service.briefing_text (Stage 7):<br/>fixed template, printed to<br/>the MI console — the pilot's brief"]
  NARR --> BRIEF
  TP --> PDATA["MissionUnderstanding.type_prior<br/>+ territory (shapes + legend,<br/>joined by colour)<br/>— Petrovich's data, schema only,<br/>not rendered, not yet consumed"]
  R -. "hidden-unit POSITIONS,<br/>enemy/neutral task text,<br/>hidden drawings" .-> NOWHERE["nowhere"]
```

**2. Who owns what**

```mermaid
flowchart LR
  subgraph CODE["Deterministic code (facts)"]
    PARSE["miz.reader / miz.tree"]
    SIDE["schema.build.find_ownship_side"]
    FILT["filter.crew_available<br/>(own-side position boundary)"]
    TYPE["filter.type_prior<br/>(per-coalition, no position)"]
    FACTS["schema.briefing_facts<br/>(date/weather/loadout/radios/nav/<br/>bullseye name/friendly_flights)"]
  end
  subgraph MODEL["Model (prose only)"]
    SYNTH["synth.prompts / synthesize<br/>own-side text → narrative sections"]
  end
  subgraph CONSOLE["MI console"]
    QUEST["player_intent.questions<br/>(legend only, no 'is this real?')"]
    RENDER["service.briefing_text<br/>(fixed template)"]
  end
  PARSE --> SIDE --> FILT
  PARSE --> TYPE
  FILT --> FACTS
  SIDE --> SYNTH
  FACTS --> RENDER
  SYNTH --> RENDER
  QUEST -. "pilot's answer, joined<br/>to drawing geometry" .-> OUT["MissionUnderstanding /<br/>RuntimeMissionUnderstanding"]
  TYPE -. "schema only, not rendered" .-> OUT
  FACTS -. "also carried, unparsed by body-layer" .-> OUT
```

**3. The position-vs-type-only classification (the easiest place to get this wrong)**

```mermaid
flowchart TD
  G["a Group, on some coalition side"] --> OWN{"is this the<br/>player's own side?"}
  OWN -- no --> ENEMY["type_prior only<br/>(never a position, never the brief)"]
  OWN -- yes --> LATE{"late_activation?"}
  LATE -- yes --> OWNLATE["type_prior only —<br/>not there yet, no position"]
  LATE -- no --> KNOWN["known position —<br/>CrewAvailableMission, Petrovich's data<br/>(hidden-on-map/planner/MFD do NOT exclude:<br/>HQ would know where its own units are)"]
```

### Implementation Plan

1. **Remove the defect: sever hidden-unit "threat" hints from the model and console.**
   Delete `filter/threat_signals.py`, `world_enrich`'s `EnrichedThreatSignal`/
   `enrich_threat_signals`, `schema.understanding.Threat`/`known_threats`,
   `runtime.compact`'s `expected_threats`/`compile._reconcile_threats`, `prompts.py`'s threat
   lines and schema entry, `synthesize.py`'s threat parsing, `questions.py`'s confidence-based
   "is that a real threat?" question, and `main.py`'s calls into the deleted functions. This alone
   fixes the own-side-hidden-units-as-threats defect (E3) and removes both unanswerable question
   types found on the two sample missions. `SCHEMA_VERSION` → 2 (field removed). Tests: delete
   `test_filter_threat_signals.py`; update every test that constructed/asserted on the removed
   fields; a regression test that a mission with ~140 hidden own-side units produces zero threat
   questions and zero `known_threats`.

2. **Own-side knowledge boundary.** `schema.build.find_ownship_side(mission: RawMission) ->
   str | None` — walk `mission.coalitions` to find which `Coalition.side` contains the resolved
   ownship group (reuses `find_ownship`, no second resolver). `filter.crew_available._is_crew_
   available` becomes side-aware: a group is "known" (kept in `CrewAvailableMission`, usable for a
   position in the brief/Petrovich's data) iff it is on the own side **and** not `late_activation`
   — `hidden`/`hidden_on_planner`/`hidden_on_mfd` no longer exclude an own-side group (answer 2:
   "HQ would know where they are"). Every group on any other side is excluded regardless of its
   flags, full stop — enemy/neutral positions wait for the fog-of-war stage (Stage 8, deferred).
   This narrows `CrewAvailableMission` from "any side's visible group" to "own side's known group"
   — the fix for alignment Finding 2 (a visible enemy group no longer becomes an "important
   location" or a route-adjacent world-model lookup target). Tests: an own-side hidden-on-map group
   is known; an own-side late-activation group is not; a visible enemy group is not (new);
   `find_ownship_side` on a mission with 0/2 player units returns `None`, matching `find_ownship`'s
   own cardinality posture.

3. **Per-coalition unit-type prior (identification only).** New `filter/type_prior.py`:
   `derive_type_priors(mission: RawMission) -> tuple[CoalitionTypePrior, ...]`, one per
   side present, walking **every** group regardless of `hidden`/`hidden_on_planner`/
   `hidden_on_mfd`/`late_activation` — this is the one place in the pipeline that deliberately reads
   past every author-only marker, on purpose, for every side including the player's own.
   `CoalitionTypePrior = {side: str, categories: frozenset[str]}` — **categories are body-layer's
   own `op_class` vocabulary (U1, answered 2026-12-07: "use the categories perception already
   uses")**: `OP_ARMORED`/`OP_COMBATHELI`/`OP_GROUPSOMETHING`/`OP_HELI`/`OP_INFANTRY`/`OP_JET`/
   `OP_LRSAM`/`OP_MRSAM`/`OP_PROPPLANE`/`OP_SHIP`/`OP_SPAAG`/`OP_SRSAM`/`OP_TRANSPORTHELI`/
   `OP_TRUCK`/`OP_UNMANNED`/`OP_ZU23`, from `body-layer/src/perception/object_model.py`'s
   `ObjectTypeProfile.op_class` — **not** the deleted `threat_signals.py`'s own six-bucket scheme,
   and not a new `manpad`/`technical`/`aa_light` split (U1's own stated recommendation is
   superseded by the user's answer — body-layer's table already separates ZU-23-style towed guns
   (`OP_ZU23`) from self-propelled (`OP_SPAAG`) and buckets MANPAD teams under `OP_INFANTRY`, which
   is exactly the separation Flaming Aleppo's overlap table needs). **Sharing mechanism, module
   independence preserved**: mission-interpreter does not import body-layer (root `CLAUDE.md`'s
   rule); `type_prior.py` carries its own copied keyword→`op_class` table, scoped to the unit-type
   strings this subproject's two sample missions actually need, following the precedent
   `miz/mission_key.py` already set for a cross-subproject value ("every subproject carries its own
   few lines... both sides' tests assert against one committed expected value... a drift in either
   implementation fails both, not just one") rather than inventing a new sharing mechanism. Never a
   position, count, name, or activation timing; never passed to the model (no world-model call, no
   synth call — it is pure code reading `RawMission` directly). Carried on `MissionUnderstanding.
   type_prior` and through, unmodified, to `RuntimeMissionUnderstanding.type_prior` — no
   reconciliation step exists because nothing in `player_intent` ever answers a question about it.
   Tests: Flaming Aleppo's own type-overlap table (T-55/BMP-2/ZU-23/infantry on both sides,
   Shilka/BMD-1/DShK/Stinger enemy-only, T-72B/BTR/Tigr/MiG-21/Mi-24P/Mi-8 own-only) reproduced as a
   fixture and asserted row-by-row against `OP_*` values; a hidden own-side unit's type appears in
   the own-side prior; no `ThreatSignal`-shaped leak (position/name/count) anywhere in the output —
   the coordinate-leak regression test `threat_signals` used to carry, re-homed here since this is
   now the one module touching every group unconditionally; **a pinning test** asserting
   `type_prior.py`'s copied `(object_type, expected_op_class)` rows match the literal values
   currently in `body-layer/src/perception/object_model.py` (copied, not imported — a future drift
   in either table fails this test, same posture `test_miz_mission_key.py` already has for its own
   shared hex constant).

4. **Deterministic briefing facts.** New `schema/briefing_facts.py`:
   `build_briefing_facts(raw: RawMission, enriched_ownship_route, own_side: str) ->
   BriefingFacts` — no model, no judgment, every value traceable to one `.miz` field or a fixed
   conversion:
   - `start_date_iso`/`start_time` from `mission.date`/`mission.start_time` (seconds → `HH:MM:SS`).
   - `side`, `flight` (unit type × count), `task` (new `Group.task: str` field — the Mission
     Editor's own plain Task string, `"CAS"`/`"Transport"`/... — added to `miz.tree.Group`/
     `_parse_group`; distinct from the route point's nested `ComboTask`, which is not surfaced).
   - `weather`: temperature, QNH in hPa/mmHg/inHg (one value, three units — mmHg is the file's
     native unit per the research note), cloud base, turbulence (`groundTurbulence × 0.1`), and one
     wind reading **per level the file defines** (`atGround`/`at2000`/`at8000` — whichever exist),
     each converted from DCS's *to*-bearing to the *from*-bearing the pilot wants
     (`(dir + 180) % 360`) and labelled with its altitude.
   - `departure_field_name`: the already-enriched WP0's `world_ref` place name (MI-2's existing
     `describe_position`/nearest-settlement resolution on the first route point) — **not** a new
     world-model lookup and **not** `route.points[0].airdromeId` (confirmed unresolvable from the
     file alone, research note). If WP0 resolves to no place name, this field is `None` and the
     rendered brief omits the line rather than guessing — see Risks.
   - `bullseye_name` (**amended 2026-12-07, moved here from Stage 5**): read by code from
     `mission.coalition.<own_side>.bullseye` (`{x, y}`, own coalition only — `miz/tree.py`'s new
     `Coalition.bullseye` field), named via the same world-model place lookup
     `departure_field_name` already calls — never the model, never the prose. A mission whose
     bullseye was never set (`{0, 0}`, confirmed real on Flaming Aleppo) resolves to no nearby
     place and the field is `None`, same "omit, don't guess" posture as `departure_field_name`.
   - `friendly_flights` (**new, U3**): `tuple[FriendlyFlight, ...]`, one per other known own-side
     group (Stage 2's own-side/not-late-activation rule, excluding ownship's own group) —
     `callsign` (the group's single unit's `Unit.callsign`, resolved from its two real shapes: the
     mapping's `name` key when present, else the bare integer itself — see research note),
     `aircraft_type` (`Unit.type`), `count` (`len(group.units)`), `frequency`/`modulation`
     (`Group.frequency`/`.modulation`, `None` if the group carries neither), and `waypoints:
     tuple[FriendlyWaypoint, ...]` — one per `Route.points[]` entry, carrying waypoint number
     (its index), location (the already-enriched `world_ref`, same enrichment WP0 gets), altitude,
     speed, ETA (time), and action, i.e. `RoutePoint`'s existing `alt`/`speed`/`eta`/`action` fields
     plus the enriched position — no new parser fields beyond `Coalition.bullseye`/`Unit.callsign`/
     `Group.frequency`/`.modulation` above, since `Route`/`RoutePoint` already carry everything
     else needed. **Carried on `BriefingFacts`, not rendered into the printed brief this pass** (U3:
     "prose for now... bring the data in for later use") — `service/briefing_text.py` (Stage 7) has
     no code path reading `friendly_flights`, matching `type_prior`'s own "data exists and travels,
     consumption is a separate future plan" posture (see "How far Petrovich's data travels in this
     plan" below).
   - `loadout`: `unit.payload.fuel` (kg) + `unit.payload.pylons[*].CLSID` as raw strings (no
     CLSID → weapon-name lookup exists in this subproject yet — rendered as the raw CLSID string
     this stage, a known gap, not a blocker: the pilot already knows their own loadout from the ME
     screen, this is a convenience echo, and a later lookup table is a pure addition here).
   - `radio_presets`: `unit.Radio` verbatim (channel → frequency per radio set) for the player's
     own unit only.
   - `nav_table`: computed from the own-side route's consecutive points — true bearing (planar
     `atan2`, DCS coordinates are already a flat projection, no geodesy needed) and distance per
     leg — explicitly labelled "true" per the user's decision, never reconciling against any
     author-written heading in the prose.
   All fields `FACT`, `basis` naming the exact `.miz` path or conversion. Tests: QNH/wind/turbulence
   conversions against Rescue Angels' own worked numbers (13:10:00 from 47400s, 227°/94° from-bearing
   from 47°/274° to-bearing, 1.3 m/s turbulence from 13); nav-table true bearings against the
   Flaming Aleppo route (057° vs. 062° disagreement in the author's prose is never consulted here);
   loadout/radio fields present and typed; `task` field round-trips through `Group`; **Rescue
   Angels' own `red`-side bullseye (`x: 136187.16`, `y: 64335.01`) resolves to a named
   `bullseye_name`, Flaming Aleppo's unset `{0, 0}` bullseye resolves to `None`**; **Rescue Angels'
   `friendly_flights` reproduces the explore-notes' own worked table** (callsigns 241/242/124/
   225/226, each `count == 1`) **and each flight's `callsign` resolves correctly from both real
   shapes** (a bare-integer group and, using a Flaming Aleppo fixture, a `{1,2,3,name}` group
   resolving to its `name`); `friendly_flights` is present on `BriefingFacts` but
   `render_pilot_briefing` (Stage 7) never reads it — asserted directly, the same "not rendered"
   proof Stage 7's own tests give `type_prior`.

5. **Narrative sections from the model.** `synth/prompts.py`/`synthesize.py` narrowed to the
   **own side's** situation + task text only (`find_ownship_side` from Stage 2; `description_text`
   plus whichever of `description_{blue,red,neutrals}_task` matches `own_side`, never the other
   sides' — closes alignment Finding 1). `RESPONSE_SCHEMA` restructured from free `purpose`/`task`/
   `known_threats` to one `BriefingNarrative` object: `mission_summary` (one line), `threat`
   (lifted from the situation text), `support`/`friendly_operations` (lists, lifted from the
   task text — not cross-checked against `CrewAvailableMission`'s own-side groups this stage, see
   U3). **No `bullseye_name` field on this object (amended 2026-12-07) — it moved to `BriefingFacts`
   (Stage 4), code-read and world-model-named, never the model's.** One `Tagged[BriefingNarrative]`
   (single epistemic tag for the whole object,
   matching the existing `purpose`/`task` single-tag precedent, not per-field tags — no consumer
   needs per-field granularity here). System prompt instructs: reformat, never invent a number,
   never add a unit/position not in the given text. Tests: a mission whose author put everything in
   `description_text` (Flaming Aleppo) produces the same section shape as one split across situation
   + task (Rescue Angels) — E9; a two-sided-briefed synthetic fixture (mission file has both
   `descriptionRedTask` and `descriptionBlueTask` non-empty) proves only the resolved own side's
   task reaches the prompt.

6. **Legend question replaces the threat questions; territory carries the shapes (amended
   2026-12-07, U5).** `player_intent/questions.py` gains `_detect_legend_questions`: read
   `mission.drawings.layers` filtered to `Common` plus the own coalition's named layer
   (`Red`/`Blue`/`Neutrals`, from Stage 2's `own_side`), `visible` objects only (U2), collect
   distinct `fillColorString` values **whose alpha byte is non-zero** (the `RRGGBBAA` format and
   the alpha-exclusion correction — see the territory-geometry decision above), and for each ask
   one `free_text` question: `"What does the <colour> area on the map mean? (nearest label:
   '<label>', if any)"` — nearest label by planar distance among the same scope's `TextBox`-shaped
   objects. No question at all if the mission has no visible, non-transparent-filled drawings in
   scope.

   New `schema/territory.py` extracts, independently of the console, every `FilledArea` (`Polygon`,
   `rect`/`free`, same visible+non-zero-alpha scope as the question) and every `TerritoryLine`
   (`Line`, same visible scope, no fill test since lines carry no fill colour) from the same
   drawing dicts — `rect` corners computed from `width`/`height`/`angle` around `(mapX, mapY)`,
   `free`/`Line` points translated from their relative offsets to absolute DCS map coordinates;
   `oval` objects are read but never emitted (excluded, see decision above).

   Answers are recorded the same way as every other `player_intent` answer (`FACT`,
   `basis=("player:console",)`). `player_intent/main.py`'s `interpret()` joins them after the
   console finishes: each `FilledArea.fill_color` is matched to the answer asked for that colour,
   producing `legend: str | None`. The joined result is forwarded into `RuntimeMissionUnderstanding`
   as a `territory: Tagged[Territory]` field for Petrovich's data, not rendered into the pilot's own
   brief (the pilot already has the map in front of them; the question and the geometry exist so
   Petrovich's own territory data holds labelled areas, not so the pilot is told their own map
   back).

   Tests: Flaming Aleppo's three visible, non-zero-alpha fill colours produce three questions and
   three-or-more joined `FilledArea`s (nearest-label matching verified against its own territory
   labels); the one reference `rect` with alpha `0x00` produces neither a question nor a
   `FilledArea`; the two `Line` objects are carried as uncaptioned `TerritoryLine`s; the three
   `oval` objects produce neither a question nor any `Territory` output; a `rect`'s computed
   outline at `angle: 0` matches its four axis-aligned corners exactly (the only angle the sample
   can prove); the hidden "Free Syrian Army" label (`visible: false`) never becomes a nearest-label
   candidate; a mission with no drawings asks nothing and yields an empty `Territory`.

7. **Printed brief: fixed template, not a key-value dump.** `service/briefing_text.py` replaced
   with `render_pilot_briefing(facts: BriefingFacts, narrative: BriefingNarrative) -> str` in the
   explore-notes' own section order: Mission / Flight / Route (nav table) / Support / Threat /
   Friendly operations / Bullseye (**amended: this line now reads `facts.bullseye_name`, not a
   narrative field — see the Stage 4/5 bullseye amendment**), then start date-time / side / flight
   / task, then Weather, then
   Take off and departure (field name, frequency, loadout), then radio presets appended at the end.
   Sentences and a nav table, not `key: value` lines (the thing this replaces). `answers_from_
   understanding`'s console-answers appendix is kept (still useful for "what did I answer"), moved
   under the new renderer. Tests: the exact worked example from explore-notes (Rescue Angels)
   rendered and diffed line-by-line against the user's own layout; the radio-presets line present
   and last; no section header printed when its content is empty (e.g. no drawings → no legend
   line) rather than printing an empty header.

8. **Fog of war for visible enemy/neutral units — deferred, not planned here.** Rule sketched by
   the user (explore notes, "Fog of war is the knowledge rule for unit positions"): what a friendly
   unit could realistically see is reported (a BMP group in the open, nearby); terrain-masked units
   are not; fixed SAM sites are known (early-warning flights pick them up); mobile SAMs are unknown
   unless radar-on and detected — "all deterministic code checks," no model. Until this stage is
   planned and built, enemy/neutral positions in both the brief and Petrovich's data come from the
   author's own prose text only (Stage 5's narrative), never from the file's visible-group list —
   Stage 2 already enforces this by excluding every non-own-side group from `CrewAvailableMission`
   regardless of visibility.

**Batches**: Stages 1–4 are pure deterministic code, no model/console change, and can go together;
Stage 5 (model) and Stages 6–7 (console/render) depend on Stages 2–4's outputs and batch together.
Performance and Security run once, after Stage 7, per root `CLAUDE.md`'s cadence rule.

### How far Petrovich's data travels in this plan

`type_prior` (Stage 3) and `territory` (Stage 6, amended — `Territory`, not a flat caption tuple)
are declared on `MissionUnderstanding`, carried unmodified through `compile_current_mission` into
`RuntimeMissionUnderstanding`, and reach body-layer exactly the way every other compact field
already does — inside `compact_artifact`, the opaque JSON blob `belief.briefing.MissionReading`
already keeps "for the later walk-through" (`plans/bl15-mission-start/plan-stage2.md`). **This plan
does not add body-layer-side parsing or any `belief/` consumer for either field.** Reasoning:
identification (telling friend from foe on a detected contact) and territory-aware behaviour are
their own unbuilt features with their own design questions (how a type-category prior interacts
with `belief/classification.py`'s specificity lattice, how a labelled area interacts with
`belief/percept.py`'s no-omniscience boundary and with contact positions in DCS map coordinates) —
designing that consumer now, without its own explore/goal-check pass, is exactly the kind of
judgment call step 1a exists to catch. Shipping the data as a typed, versioned, transported field
now (rather than leaving it in `RawMission` only) is what the explore notes actually asked for ("I
use it... Petrovich will need to use its data") — the "will need to" is honoured by making the data
exist and travel; "use" is a separate, future plan. **The U5 amendment changes what travels, not
whether it travels or who consumes it**: `Territory` now carries real outline geometry in DCS map
coordinates (not just captions), which is what a future territory-aware consumer would need to
actually compare against a contact's position — but no such comparison is built or planned by this
pass.

**`friendly_flights` (Stage 4, U3) travels exactly the same way, one level down.** It sits on
`BriefingFacts`, not directly on `MissionUnderstanding`, but `briefing_facts` itself is already a
`Tagged[BriefingFacts]` field carried unmodified through `compile_current_mission` — so
`friendly_flights` reaches `RuntimeMissionUnderstanding`/`MissionReading` the same way `type_prior`
does, with no separate wiring needed. Same "ships now, consumed later" posture: U3's own words
("bring the data in for later use") are honoured by making it exist and travel; no `belief/`
consumer, no rendering into the printed brief, is added by this plan.

### Invariants

- **DCS authoritative / code owns facts** — `BriefingFacts` is 100% code-derived; the model never
  touches a number, unit, frequency, or position.
- **No omniscience / author-only filter, departure recorded** (root `CLAUDE.md`: MI "must filter
  out mission-author-only knowledge... before it reaches the crew layer"). `filter.type_prior`
  (Stage 3) is a **deliberate, stated exception** for unit *types* only: it reads every hidden/
  late-activation group on every side, including the enemy's, specifically to produce a
  per-coalition type-category set for identification. This never includes a position, count, name,
  or activation timing, and never reaches the player-facing brief (`service/briefing_text.py` has
  no code path that can read `type_prior`). The exception is scoped to this one module and this one
  output shape — a future reviewer must not "fix" this back toward dropping hidden-unit information
  entirely, and must not widen it to let a position or count through. User direction, explore
  notes, "Refined 2026-12-07."
- **Fog of war** — enemy/neutral unit *positions* stay out of both outputs until Stage 8 is
  separately planned; Stage 2's side filter is the structural enforcement, not a convention.
- **Module independence** — no new cross-subproject seam; this plan is entirely inside
  mission-interpreter plus the existing world-model HTTP client (already used for route-point
  enrichment, not newly added).
- **Sane values, always** — every `BriefingFacts` numeric conversion (QNH, wind bearing, turbulence,
  true-course bearings) is a fixed, checked formula; no value is ever a plausible-looking default —
  a missing source field leaves that line absent from the rendered brief, not filled with a guess.

### Risks & Unknowns

- **Departure field name via WP0's world_ref is an assumption, not confirmed against this specific
  mission's world-model build** — if the theatre's gazetteer doesn't carry military airfields as
  named settlements, WP0 resolves to nothing and the line is omitted (Stage 4's stated fallback).
  Worth a quick check against a built Syria store before Stage 4 is reviewed as done.
- **Loadout CLSIDs are not resolved to weapon names** — a known, stated gap (Stage 4), not a
  blocker; a CLSID→name lookup is a pure addition later, same posture as the deferred frequency/QFE
  lookup.
- **Support/Friendly-operations sections (Stage 5) are pure prose reformatting, not cross-checked
  against `CrewAvailableMission`'s own-side groups** — see U3. If a mission's task text and its
  actual own-side groups disagree (text mentions a flight that isn't in the file, or omits one that
  is), the brief will read the text's version uncontested. Both sample missions' text and file
  agreed closely enough that this wasn't visible; the next mission checked might show it.
- **`type_prior`'s category table (Stage 3) is a hand-maintained, deliberately incomplete lookup,
  copied from body-layer rather than extended (U1, amended 2026-12-07)** — an unmapped DCS unit
  type surfaces as whatever `op_class` default body-layer's own table resolves to (not a new
  `"unknown"` bucket this plan invents), same posture the deleted `threat_signals.py` already had;
  this plan copies the subset of `op_class` rows the two sample missions need, not the full table,
  so a unit type absent from both samples is a real near-term gap — the pinning test only proves
  the copied rows agree with body-layer's, not that the copy is complete.
- **The copied `op_class` vocabulary can drift from body-layer's own table** — the pinning test
  (Stage 3) catches a drift in the rows it covers, but nothing re-runs it automatically when
  body-layer's table changes; a reviewer touching `object_model.py` would need to know this test
  exists. Same exposure `mission_key`'s own copy accepts, not a new risk class.
- **SCHEMA_VERSION bump (→2) invalidates every reading stored under version 1** — `service/store.py`
  already treats a mismatched version as "not current" (BL-15 Stage 1), so this is a correct,
  already-handled re-read, not a migration risk — flagging only so Implementer doesn't add migration
  code that isn't needed.
- **`rect` corner computation is untested against a non-zero `angle` (Stage 6, U5)** — the only
  `rect` object in the sample has `angle: 0`, so the rotation formula is unverified against a real
  rotated rectangle; a synthetic fixture with a non-zero angle should be added rather than trusting
  the formula on the real sample alone.
- **`oval` is excluded from territory entirely (Stage 6, U5)** — if a future mission ships a
  genuinely filled oval (non-zero fill alpha), that area is silently absent from `Territory` rather
  than reported with a coarse approximation. Named here as a known gap, not a defect to "fix" by
  guessing an ellipse-to-polygon sampling scheme no sample has justified yet.
- **The `RRGGBBAA` alpha-byte fill test is confirmed on one mission's objects only** — Flaming
  Aleppo happens to contain exactly one non-zero-colour, zero-alpha object (the reference
  rectangle) to prove the exclusion is needed; a mission that never exercises this boundary (every
  fill either fully opaque or fully transparent) would not have caught a wrong byte-order
  assumption on its own. Re-check against Rescue Angels' drawings (if it has any) before relying on
  this further.

### Second-order effect

This settles the shape `MissionUnderstanding`/`RuntimeMissionUnderstanding` carries before BL-7's
future identification work designs its own consumer — that work can now assume a stable
`type_prior`/`territory` field (now carrying real outline geometry, not just captions — U5) exists
rather than discovering mid-plan that threat_signals' old position-bearing shape has to be reworked
first, or that territory needs a geometry pass added on top of a captions-only first cut. It also
removes the one console-question pattern ("is that a real threat?") that the fog-of-war stage
(Stage 8) would otherwise have had to account for or remove itself.

### Decisions Requiring User Input

**Answered 2026-12-07 (user, verbatim):** U1 — *"use the categories perception already uses"*;
U2 — *"as recommended"*; U3 — *"prose for now. But bring the data in for later use. Bring also
other friendly flight's waypoint data (wp number, location, alt, speed, time, action at wp)."*;
U4 — *"OK for the bullseye amend"* (main loop's flag, accepted); U5 — *"carry the shapes, they are
necessary"* (plan-aligner's Finding 2, main loop's relay). Full account of each answer and what it
changed in this plan: the "Decisions, amended 2026-12-07 (user)" section near the top for U1–U4,
"Decisions, amended 2026-12-07 (second pass — territory carries the shapes)" for U5.

- **U1: Type-prior coarsening granularity (Stage 3).** The old `_UNIT_TYPE_CATEGORY` table's six
  categories (armor/aaa/logistics/sam/infantry/unknown) collapse Flaming Aleppo's enemy-only Shilka,
  BMD-1, DShK technicals and Stinger MANPADs into just two buckets (aaa, armor/unknown), losing the
  separation that makes the prior useful for that mission's "only enemy" rows. — Originally
  recommended extending the table with new categories (`manpad`/`technical`/`aa_light`); **answered
  instead**: use body-layer's own `op_class` vocabulary, copied (not imported) into
  `filter/type_prior.py`, which already has the needed separation (`OP_ZU23` vs. `OP_SPAAG`,
  MANPAD teams under `OP_INFANTRY`) without a new scheme. Built: Stage 3, as amended.
- **U2: Drawing-layer scope for the legend question (Stage 6).** `Common` only, or `Common` plus the
  player's own coalition's named layer (`Red`/`Blue`/`Neutrals`)? — Recommended both; **answered: as
  recommended**, no change to Stage 6.
- **U3: Do Support/Friendly-operations sections (Stage 5) cross-check against the file's own own-side
  groups, or stay pure prose reformatting this pass?** — Recommended pure prose reformatting;
  **answered: prose stays, and own-side flights' structured data (callsign, type, count, frequency,
  route waypoints) is additionally carried on `BriefingFacts` for later use, not rendered this
  pass.** Built: Stage 4's `friendly_flights` field, as amended; Stage 5 unchanged.
- **U4: Bullseye source (raised by the main loop, not originally posed as a U-item).** Read by code
  from `mission.coalition.<own_side>.bullseye`, named via the world-model place lookup, moved from
  Stage 5's narrative to Stage 4's facts — **answered: accepted.** Built: Stage 4's `bullseye_name`
  field; Stage 5's `BriefingNarrative` no longer carries this field at all.
- **U5: Territory as caption-only legend answers, or carrying the drawing geometry (Stage 6,
  raised by `plan-aligner`'s Finding 2).** Caption-only `territory_legend: tuple[Tagged[str], ...]`
  could not satisfy E7 ("Petrovich holds labelled... territory... as the pilot labelled them")
  since nothing connected a caption back to an area — recommended deferring the labelled-geometry
  object to a later, named stage; **answered: carry the shapes, they are necessary.** Built: Stage
  6's `schema/territory.py` (`FilledArea`/`TerritoryLine`/`Territory`), replacing the flat caption
  tuple; see the "Decisions, amended 2026-12-07 (second pass — territory carries the shapes)"
  section for the full account of what geometry each DCS drawing primitive carries and how each is
  represented or excluded.
