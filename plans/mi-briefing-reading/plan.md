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

### Affected Modules / Files

- `mission-interpreter/src/filter/threat_signals.py` — **deleted**. Its one deterministic
  lookup table (`_UNIT_TYPE_CATEGORY`) moves, unchanged, into the new type-prior module (Stage 3);
  everything else (`ThreatSignal`, `derive_threat_signals`) is retired with the mechanism it served.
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
- `mission-interpreter/src/filter/type_prior.py` (new, Stage 3) — walks every group on every side,
  every visibility flag, no filtering at all; emits one `CoalitionTypePrior` per side (a coarsened
  type-category set, never a position/count/name). Reuses `threat_signals.py`'s old
  `_UNIT_TYPE_CATEGORY` table verbatim.
- `mission-interpreter/src/schema/briefing_facts.py` (new, Stage 4) — `BriefingFacts`: date/time
  (ISO), side/flight/task, weather (converted units, from-bearing wind only), departure field name,
  loadout, own-aircraft radio presets, nav table (true courses). All FACT, all code, no model call.
- `mission-interpreter/src/player_intent/questions.py` — drops the `known_threats` confidence
  question (Stage 1); gains the map-legend question (Stage 6).
- `mission-interpreter/src/player_intent/main.py` — `interpret()` resolves the own side once and
  threads it through; drops the threat-signal calls (Stage 1).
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
  ENR --> BF["schema.briefing_facts (Stage 4):<br/>date/time, weather, loadout,<br/>radios, departure field, nav table<br/>— all FACT, no model"]
  R --> OWNTEXT["own side's situation + task text only<br/>(Stage 2's side resolution)"]
  OWNTEXT --> NARR["synth (Stage 5): model turns prose<br/>into the brief's narrative sections<br/>— never invents a number"]
  R --> DRAW["drawings.layers: Common +<br/>own coalition, visible only"]
  DRAW --> LEGQ["player_intent.questions (Stage 6):<br/>'what does this colour mean?'"]
  LEGQ -. pilot's answer .-> BRIEF
  BF --> BRIEF["service.briefing_text (Stage 7):<br/>fixed template, printed to<br/>the MI console — the pilot's brief"]
  NARR --> BRIEF
  TP --> PDATA["MissionUnderstanding.type_prior<br/>+ territory (legend answer)<br/>— Petrovich's data, schema only,<br/>not rendered, not yet consumed"]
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
    FACTS["schema.briefing_facts<br/>(date/weather/loadout/radios/nav)"]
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
  QUEST --> RENDER
  TYPE -. "schema only, not rendered" .-> OUT["MissionUnderstanding /<br/>RuntimeMissionUnderstanding"]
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
   `CoalitionTypePrior = {side: str, categories: frozenset[str]}` — categories from the
   `_UNIT_TYPE_CATEGORY` table carried over verbatim from the deleted `threat_signals.py`, extended
   with the categories the Flaming Aleppo check needs to actually separate (`manpad`, `technical`,
   `aa_light` for ZU-23-style emplacements vs. `aaa` for radar-guided) — see U1. Never a position,
   count, name, or activation timing; never passed to the model (no world-model call, no synth
   call — it is pure code reading `RawMission` directly). Carried on `MissionUnderstanding.
   type_prior` and through, unmodified, to `RuntimeMissionUnderstanding.type_prior` — no
   reconciliation step exists because nothing in `player_intent` ever answers a question about it.
   Tests: Flaming Aleppo's own type-overlap table (T-55/BMP-2/ZU-23/infantry on both sides,
   Shilka/BMD-1/DShK/Stinger enemy-only, T-72B/BTR/Tigr/MiG-21/Mi-24P/Mi-8 own-only) reproduced as a
   fixture and asserted row-by-row; a hidden own-side unit's type appears in the own-side prior; no
   `ThreatSignal`-shaped leak (position/name/count) anywhere in the output — the coordinate-leak
   regression test `threat_signals` used to carry, re-homed here since this is now the one module
   touching every group unconditionally.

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
   loadout/radio fields present and typed; `task` field round-trips through `Group`.

5. **Narrative sections from the model.** `synth/prompts.py`/`synthesize.py` narrowed to the
   **own side's** situation + task text only (`find_ownship_side` from Stage 2; `description_text`
   plus whichever of `description_{blue,red,neutrals}_task` matches `own_side`, never the other
   sides' — closes alignment Finding 1). `RESPONSE_SCHEMA` restructured from free `purpose`/`task`/
   `known_threats` to one `BriefingNarrative` object: `mission_summary` (one line), `threat`
   (lifted from the situation text), `support`/`friendly_operations` (lists, lifted from the
   task text — not cross-checked against `CrewAvailableMission`'s own-side groups this stage, see
   U3), `bullseye_name`. One `Tagged[BriefingNarrative]` (single epistemic tag for the whole object,
   matching the existing `purpose`/`task` single-tag precedent, not per-field tags — no consumer
   needs per-field granularity here). System prompt instructs: reformat, never invent a number,
   never add a unit/position not in the given text. Tests: a mission whose author put everything in
   `description_text` (Flaming Aleppo) produces the same section shape as one split across situation
   + task (Rescue Angels) — E9; a two-sided-briefed synthetic fixture (mission file has both
   `descriptionRedTask` and `descriptionBlueTask` non-empty) proves only the resolved own side's
   task reaches the prompt.

6. **Legend question replaces the threat questions.** `player_intent/questions.py` gains
   `_detect_legend_questions`: read `mission.drawings.layers` filtered to `Common` plus the own
   coalition's named layer (`Red`/`Blue`/`Neutrals`, from Stage 2's `own_side`), `visible` objects
   only (U2), collect distinct `fillColorString`/`colorString` values, and for each ask one
   `free_text` question: `"What does the <colour> area on the map mean? (nearest label: '<label>',
   if any)"` — nearest label by planar distance among the same scope's `TextBox`-shaped objects.
   No question at all if the mission has no visible drawings in scope. Answers are recorded the same
   way as every other `player_intent` answer (`FACT`, `basis=("player:console",)`) but have no
   reconciliation step — they are forwarded into `RuntimeMissionUnderstanding` as a
   `territory_legend: tuple[Tagged[str], ...]` field for Petrovich's data, not rendered into the
   pilot's own brief (the pilot already has the map in front of them; the question exists so
   Petrovich's own territory data has a legend, not so the pilot is told their own map back).
   Tests: Flaming Aleppo's three fill colours produce three questions, nearest-label matching
   verified against its own territory labels; the hidden "Free Syrian Army" label (`visible: false`)
   never becomes a nearest-label candidate; a mission with no drawings asks nothing.

7. **Printed brief: fixed template, not a key-value dump.** `service/briefing_text.py` replaced
   with `render_pilot_briefing(facts: BriefingFacts, narrative: BriefingNarrative) -> str` in the
   explore-notes' own section order: Mission / Flight / Route (nav table) / Support / Threat /
   Friendly operations / Bullseye, then start date-time / side / flight / task, then Weather, then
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

`type_prior` (Stage 3) and `territory_legend` (Stage 6) are declared on `MissionUnderstanding`,
carried unmodified through `compile_current_mission` into `RuntimeMissionUnderstanding`, and reach
body-layer exactly the way every other compact field already does — inside `compact_artifact`, the
opaque JSON blob `belief.briefing.MissionReading` already keeps "for the later walk-through"
(`plans/bl15-mission-start/plan-stage2.md`). **This plan does not add body-layer-side parsing or any
`belief/` consumer for either field.** Reasoning: identification (telling friend from foe on a
detected contact) is its own unbuilt feature with its own design questions (how a type-category
prior interacts with `belief/classification.py`'s specificity lattice, how territory interacts with
`belief/percept.py`'s no-omniscience boundary) — designing that consumer now, without its own
explore/goal-check pass, is exactly the kind of judgment call step 1a exists to catch. Shipping the
data as a typed, versioned, transported field now (rather than leaving it in `RawMission` only) is
what the explore notes actually asked for ("I use it... Petrovich will need to use its data") — the
"will need to" is honoured by making the data exist and travel; "use" is a separate, future plan.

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
- **`type_prior`'s category table (Stage 3) is a hand-maintained, deliberately incomplete lookup**
  — an unmapped DCS unit type surfaces as `"unknown"`, same posture the deleted `threat_signals.py`
  already had; this plan extends the table's categories (U1) but does not make it exhaustive.
- **SCHEMA_VERSION bump (→2) invalidates every reading stored under version 1** — `service/store.py`
  already treats a mismatched version as "not current" (BL-15 Stage 1), so this is a correct,
  already-handled re-read, not a migration risk — flagging only so Implementer doesn't add migration
  code that isn't needed.

### Second-order effect

This settles the shape `MissionUnderstanding`/`RuntimeMissionUnderstanding` carries before BL-7's
future identification work designs its own consumer — that work can now assume a stable
`type_prior`/`territory_legend` field exists rather than discovering mid-plan that threat_signals'
old position-bearing shape has to be reworked first. It also removes the one console-question
pattern ("is that a real threat?") that the fog-of-war stage (Stage 8) would otherwise have had to
account for or remove itself.

### Decisions Requiring User Input

- **U1: Type-prior coarsening granularity (Stage 3).** The old `_UNIT_TYPE_CATEGORY` table's six
  categories (armor/aaa/logistics/sam/infantry/unknown) collapse Flaming Aleppo's enemy-only Shilka,
  BMD-1, DShK technicals and Stinger MANPADs into just two buckets (aaa, armor/unknown), losing the
  separation that makes the prior useful for that mission's "only enemy" rows. — **Recommend**:
  extend the table with a handful of new categories (`manpad`, `technical`, `aa_light` for towed/
  emplaced guns vs. radar `aaa`) rather than inventing a different coarsening scheme; keep it a flat
  category string, not a hierarchy — why: matches the existing, proven mechanism and the explore
  notes' own "family or category level" suggestion; a hierarchy is unneeded complexity until a
  second mission shows the flat table losing a real distinction.
- **U2: Drawing-layer scope for the legend question (Stage 6).** `Common` only, or `Common` plus the
  player's own coalition's named layer (`Red`/`Blue`/`Neutrals`)? — **Recommend**: both (as scoped
  above); why: the per-coalition layers exist as a real, separate structure (confirmed this pass),
  and an own-side-only territory marking left there would otherwise never reach the pilot or
  Petrovich — the enemy/neutral layers stay excluded, matching the fog-of-war rule.
- **U3: Do Support/Friendly-operations sections (Stage 5) cross-check against the file's own own-side
  groups, or stay pure prose reformatting this pass?** — **Recommend**: pure prose reformatting for
  this plan (as scoped in Stage 5); why: both sample missions' text and file already agree closely,
  cross-checking is real new design work (how to merge a code fact with a model paraphrase without
  either silently overriding the other), and it can be added later as a pure refinement to Stage 5's
  prompt/parse without touching anything else in this plan.
