# BL-B12 — Coalition/IFF for contact reports: plan

DCS World video game add-on (Mi-24P), single-player; nothing here touches real hardware.

Architect pass 2026-12-16, performed by the main loop (`/non-agentic-workflow`), session model
Opus. Inputs: `plans/bl-b12-iff/explore-notes.md` (rounds 1–4, verbatim), `alignment.md` (goal
check E1–E12, answers Q1–Q8), `body-layer/ROADMAP/BL-B12.md`, `mission-interpreter/ROADMAP/MI-B7.md`.

### Goal

Petrovich tells the pilot whose side a contact is on — an **area** from a briefing-derived,
pilot-correctable area picture, and an **IFF verdict** (friendly / enemy / neutral / hostile,
"suspected" when weak) only when something about the unit supports it — never from DCS truth,
never "unknown", leaning enemy when unsure; the pilot can set a verdict by voice and it sticks.

### Effort/value (step 1a)

Large: three subprojects (mission-interpreter, body-layer, audio-adapter), nine stages. The value
is high and squarely in the copilot's job (identification is his main responsibility, `CLAUDE.md`
"Whose job is whose"; IFF ranked second after detection, 2026-11-02). Not flagged as a bad trade.
**The cheap path to most of the value is the order of the stages**: Stages 1 and 5–6 alone give
"Vehicles, 2 o'clock, 6 km, enemy area" and "Enemy BMPs" from briefed positions and one-side
types. Correction (Stage 3), hostile (7), voice override (8) and looks (9) each add on top and can
be cut or reordered at any boundary (U9).

### What already exists (reused, not rebuilt)

| Need | Existing thing | Where |
|---|---|---|
| Carry briefing data to body-layer | `RuntimeMissionUnderstanding` → `MissionReading.compact_artifact` (opaque dict) | `mission-interpreter/src/runtime/compact.py`, `body-layer/src/belief/briefing.py` |
| Type prior per side (incl. hidden groups, IFF only) | `type_prior: CoalitionTypePrior(side, categories=op_class set)` | `mission-interpreter/src/filter/type_prior.py` |
| Drawn territory + legend | `territory: Territory(areas, lines)`, legend question | `mission-interpreter/src/schema/territory.py` |
| Briefed friendly positions | `BriefingFacts.friendly_ground` (x, y, unit_types), `friendly_flights` (waypoints) | `mission-interpreter/src/schema/briefing_facts.py` |
| Drawing on the pilot's map | "Draw on map" → HQ sheet on raster-chart-viewer (`chart_route_sender`) | MI-B10/B12/B13 |
| Briefing questions | MI-5 console questions (`detect_questions`), `--no-questions` | `player_intent/questions.py`, MI-B7 |
| "Within reach of us" | `threat.envelope_for(ClassificationBelief)` — belief-keyed, no fallback | `body-layer/src/belief/threat.py` |
| Firing at us / visible firing | `Percept.targets_ownship`, `Percept.firing_visible` | `body-layer/src/belief/percept.py` |
| Group movement, heading | `Group.movement_state`, `heading_deg`, `heading_confidence` (mean resultant length) | `body-layer/src/belief/groups.py` |
| "<what> <clock>" target resolution | `CrewConsole._resolve_follow_target` (call it, do not extend — its docstring) | `body-layer/src/belief/crew_console.py` |
| "that"/"it" | `belief.referent` | `body-layer/src/belief/referent.py` |
| Re-report when a group changes | group delta taxonomy (`last_spoken_signature`) | `body-layer/src/belief/groups.py`, `callouts.py` |
| Exact-location looks for watched contacts | `optic_policy` "Priority 4" predicate | `body-layer/src/belief/optic_policy.py` ~l.1731 |

Constants grep (step 3a): no existing constant governs border distance, briefed-position match,
or movement-into-area. Near neighbours, deliberately **not** reused: `range_bands.CLOSE_RANGE_M`
(2 km) is a spoken range band, a different question; `chart_route_sender.ALLIED_GROUND_RADIUS_M`
(1 km) **is** reused in spirit as the briefed-position match radius (U4) — the pilot sees that
circle on his map, so "friendly position" means "inside the circle you were shown".

### Design Overview (diagrams)

**Who owns what.**

```mermaid
flowchart LR
  subgraph MI[mission-interpreter · pre-flight]
    miz[.miz + briefing] --> anchors[Area anchors<br/>side · point · source · confidence]
    miz --> terr[Drawn territory + legend]
    miz --> prior[Type prior per side]
    miz --> fg[Briefed friendly ground]
    anchors --> page[Brief page Areas card<br/>+ Draw on map sheet]
    page -. pilot reads .-> pilot((Pilot))
    pilot -- console answers --> anchors
  end
  anchors & terr & prior & fg --> rmu[RuntimeMissionUnderstanding<br/>area_picture added]
  rmu -->|GET /readings| BL
  subgraph BL[body-layer · in flight]
    ap[AreaPicture<br/>area_of · border distance] --> iff[IFF evaluator<br/>pure, per contact]
    cues[Belief cues:<br/>classification · group motion · firing] --> iff
    ovr[Pilot verdicts] --> iff
    iff --> ib[IffBelief per contact<br/>verdict · strength · basis]
    ib --> speech[Report tokens<br/>+ change callout]
    ib --> looks[Exact-location looks]
  end
  voice[audio-adapter:<br/>set identification ...] --> ovr
```

**How a verdict is reached** (per contact, every reconcile; strongest cue first, user round 1):

```mermaid
flowchart TD
  start([contact]) --> p{pilot set a verdict?}
  p -- yes --> pv[pilot verdict stands<br/>contradicting cue → reported once, not applied]
  p -- no --> fire{firing at us?}
  fire -- yes --> H[enemy · hostile]
  fire -- no --> bf{inside a briefed<br/>friendly position?}
  bf -- yes --> en{enemy-only type<br/>or enemy movement?}
  en -- yes --> sef["suspected enemy, friendly position" (Q5)]
  en -- no --> F[friendly]
  bf -- no --> ty{class fielded by<br/>one side only?}
  ty -- yes --> T[that side, plain]
  ty -- no --> mv{armour moving deeper<br/>into one area, near front?}
  mv -- into friendly --> SE[suspected enemy]
  mv -- into enemy --> U8{{U8}}
  mv -- no --> none[no verdict — area only]
  T & SE & F --> mix{group members disagree<br/>or group straddles border?}
  mix -- yes --> none
  mix -- no --> hz{enemy and in reach /<br/>firing visible?}
  hz -- yes --> H2[hostile]
  hz -- no --> out([verdict])
```

**What gets spoken** (user rounds 2–4):

```mermaid
flowchart LR
  r[report line] --> v{verdict?}
  v -- yes --> vw["Enemy / Suspected enemy / Friendly / Neutral / Hostile + what, clock, range"]
  v -- no --> w["what, clock, range"]
  vw & w --> a{area picture exists AND<br/>contact ≤ 2 km of border<br/>OR contact area ≠ ownship area?}
  a -- yes --> at[", enemy area"]
  a -- no --> done[.]
```

Verdict change (not enemy↔hostile, Q4): one line, *"<what> <clock>, now enemy"* (wording U6).

### Area picture — the model

**Anchors, not polygons.** The area picture MI sends is a list of **side-labelled anchor points**
(friendly / enemy / neutral, each with source and confidence). A point's area is the side of its
nearest anchor (a Voronoi partition); its distance to the border is the distance to the
perpendicular bisector of its nearest friendly–enemy anchor pair,
`(|p−e|² − |p−f|²) / (2|e−f|)`, signed. Beyond `AREA_ANCHOR_REACH_M` of every anchor there is no
area. Why anchors: (1) every source the user named is a point or a few points (an airfield, a
group, a target, a waypoint, a named place); (2) a correction is adding, removing or relabelling
one anchor — exactly what a text answer can do (Q7: *"text answers for Petrovich"*); (3) runtime
cost is a nearest-neighbour over tens of points. The drawn border on the pilot's map is derived
from the same anchors, so what he corrects is what Petrovich uses.

**One side only is no picture** (plan check finding 1). With anchors of only one side there is no
border, and nearest-anchor would call the whole theatre that side's area — "friendly area"
everywhere, including over enemy ground the briefing never mentioned. So an area picture needs
anchors of at least two sides (or a legended drawing); otherwise it is absent, E9 applies (no area
token), and the brief page says *"No enemy area known — answer the question to add one."*

**Precedence.** Drawn, legend-answered filled areas (`territory`) win where they cover a point;
anchors fill the rest. Unlegended drawings are ignored (`legend is None` → not an area).

**Sources (round 2 A), first cut:**

| Source | Side | Confidence | Stage |
|---|---|---|---|
| Own-side known groups (ground, and parked/starting aircraft = own airfields) — `crew_available` | friendly | high | 1 |
| Own route: start point and legs before the first attack waypoint | friendly | medium | 1 |
| A waypoint carrying an attack task (own flight or a friendly flight) — the waypoint's position; a **static** target's own position (the same no-omniscience rule `briefing_facts._target_place_name` already applies: a mobile target's position is never read) | enemy | medium | 1 |
| Briefing text: places named as enemy / front (model reading → world-model place lookup) | enemy/friendly | low | 4 (U2) |
| Pilot console answers | any | FACT | 3 |

Own airfields by coalition from the `.miz` `warehouses` file is **not** used: unverified, and own
aircraft parked at an airfield already anchor it. Recorded as a risk, not investigated now.

### Affected Modules / Files

mission-interpreter
- `src/schema/area_picture.py` (new) — `AreaAnchor(side, x, y, source, confidence, label)`,
  `AreaPicture(anchors)`; derivation from `CrewAvailableMission` + route + briefing facts. Pure code.
- `src/schema/understanding.py`, `src/runtime/compact.py`, `src/runtime/compile.py` — add
  `area_picture: Tagged[AreaPicture] | None`, carried through like `territory`.
- `src/player_intent/questions.py`, `main.py` — area questions; answers fold into anchors.
- `src/service/chart_route_sender.py`, `server.py`, brief page (`schema/pilot_brief_page.py` and
  static page) — Areas card + "Draw on map" areas sheet (border polyline + anchor marks).
- `src/synth/` — Stage 4 only (U2).

body-layer
- `src/belief/mission_phase.py` — parse `area_picture`, `territory`, `type_prior`,
  `briefing_facts.friendly_ground` out of the compact artifact (fail loud on malformed, absent =
  none; `math.isfinite` on every coordinate, non-finite = absent).
- `src/belief/area_picture.py` (new, leaf) — `area_of(x, z)`, `border_distance_m(x, z)`.
- `src/belief/iff.py` (new) — `IffBelief` dataclass; state params (cue queries over belief) and one
  `evaluate_iff(...)` "when" function, separate from the speech action (root `CLAUDE.md`,
  "Behaviour as actions and params").
- `src/belief/contacts.py` — `Contact` carries `iff: IffBelief | None` (or a side store keyed by
  contact id — Implementer picks after grepping construction sites; see Co-moving Fields).
- `src/belief/speech.py`, `callouts.py`, `groups.py` — verdict/area tokens in contact and group
  reports; verdict joins the group's spoken signature so the existing delta path re-reports a
  change.
- `src/belief/utterance.py`, `crew_console.py` — `set identification …` handler, readback,
  contradiction line.
- `src/belief/optic_policy.py` — believed-enemy joins the exact-location predicate.
- `src/tuning.py` → `config/defaults.toml` — every constant below.

audio-adapter
- `src/vocabulary.py`, `src/rule_patterns.py`, `src/command_matcher.py` — `set identification
  <what> <where> is friendly|enemy|neutral` → structured command (descriptor/clock/range + verdict),
  same shape as `follow`.

### Implementation Plan

**Stage 1 — MI: area anchors from code-only sources.** `AreaPicture` schema, derivation from
own-side groups, own route, target waypoints/friendly-flight targets; carried into
`MissionUnderstanding` and `RuntimeMissionUnderstanding`. No model. Tests on both sample missions
(`M04.miz`, Rescue Angels): anchor counts and sides, nothing from an enemy-side group's position
(fog of war, `crew_available` boundary — a test asserts no anchor sits at an enemy unit's position).

**Stage 2 — MI: show it.** Brief page "Areas" card (anchors listed by side, source, MGRS) and a
"Draw on map" areas sheet: border polyline (bisector segments between opposite-side Voronoi cells,
clipped to the fitted chart) in own-coalition colour + small anchor marks. Reuses MI-B13's sheet
path and 500-mark cap handling.

**Stage 3 — MI: correct it (closes MI-B7 for the legend and area questions).** Console questions:
per medium/low-confidence anchor *"<label> (<MGRS>): enemy, friendly or neutral? (enter = keep)"*;
one free-text *"Places held by the enemy? (names, blank for none)"* resolved via world-model place
lookup into enemy anchors at FACT; neutral question only when the type prior shows a neutral side
with units (round 2 D). Legend question stays. Turn on only these (MI-B7 "Done when").

**Stage 4 — MI: briefing text (U2, recommend defer).** Model extracts places named as enemy-held
/ front from the narrative; world-model lookup; low-confidence anchors, always asked about in
Stage 3's questions.

**Stage 5 — body-layer: belief.** Parse the four inputs; `area_picture.py`; `iff.py` evaluator per
the verdict diagram; `IffBelief(verdict, strength: plain|suspected, basis, pilot_set,
since_sim)`; group unanimity / straddle rule (Q2). No speech yet — `belief_truth_log` gains the
verdict beside DCS truth so a sortie can score it (`#needs-flight`).

**Stage 6 — body-layer: speech.** Verdict word ahead of the unit type; area token by the area rule
(Q1, G); "suspected" (Q6); *"suspected enemy, friendly position"* (Q5); verdict-change line (not
enemy↔hostile, Q4). Never "unknown".

**Stage 7 — hostile.** `hostile` = verdict enemy AND (ownship inside `envelope_for(classification)`
reach, range from ownship now; or `targets_ownship`; or `firing_visible`). Firing at us also makes
an unknown contact enemy·hostile. Not a fourth verdict for change callouts (Q4). Fighters:
deferred to `[[BL-B163]]` — no aircraft `op_class` exists.

**Stage 8 — voice override.** audio-adapter rule → body-layer handler; target by referent or
`_resolve_follow_target`; readback *"Copy, <what> <clock> friendly"*; sets `pilot_set` on every
member contact; persists by contact id (survives lost/reacquired via object permanence); evidence
against it → one line *"<what> <clock>, firing at us"* style, verdict unchanged (Q3).

**Stage 9 — looks.** Believed enemy (plain or suspected, or hostile) joins `optic_policy`'s
exact-location predicate (BL-B110 hook).

Batches for perf/sec: 1–3 (MI), 5–6, 7–9 — or one batch if built back to back.

### Co-moving Fields

Trigger 6a fires: `verdict` is written internally (evaluator) and externally (pilot command), and
`last_spoken_verdict` must move with it. Implementer builds the final table **by grepping every
construction site** of `IffBelief` and of the carrier (`Contact(`/`replace(contact` or the side
store) — this table is the transition view:

| Field | Written by | Transition | Must hold after |
|---|---|---|---|
| `verdict`, `strength`, `basis` | evaluator | reconcile with new cue | recomputed unless `pilot_set` |
| `pilot_set` | pilot command | set identification | `True`; `verdict` = pilot's; `last_spoken_verdict` = pilot's (readback is the announcement — no change line follows) |
| `verdict` | evaluator | reconcile while `pilot_set` | unchanged; a contradicting cue sets `contradiction_spoken_for` once |
| `last_spoken_verdict` | speech | report/change line spoken | equals the verdict spoken |
| all | contact merge/split (association) | merge | `pilot_set` survives if any merged contact had it and they agree; disagree → keep neither, speak nothing, log |
| all | mission reset | new mission | cleared (runner reset) |

### Constants (all `tuning.py`, rendered in `defaults.toml`)

| Constant | First cut | Source |
|---|---|---|
| `IFF_AREA_BORDER_SPEAK_M` | 2000 m (1000–5000) | user, round 3 G: *"<= 2km, configurable"* |
| `IFF_BRIEFED_POSITION_MATCH_M` | 1000 m (300–3000) | the 1 km circle the pilot is shown (MI-B13); U4 |
| `IFF_MOVEMENT_FRONT_BAND_M` | 10 000 m (2–30 km) | stated first cut: "near frontline" (round 1) |
| `IFF_MOVEMENT_MIN_HEADING_CONFIDENCE` | 0.7 (0.3–0.95) | stated first cut over `heading_confidence` (mean resultant length) |
| `IFF_MOVEMENT_DEEPER_MAX_ANGLE_DEG` | 60° (20–80) | stated first cut: heading within this of the border normal |
| `AREA_ANCHOR_REACH_M` (MI side, plain constant — no loader outside body-layer) | 40 km | stated first cut |

### Risks & Unknowns

- **Voronoi borders are crude.** A front is rarely the bisector of a target and a friendly group.
  Mitigated by the map drawing (the pilot sees it) and answers; it is why E1 makes correction
  mandatory, and why near-border wording is "area", not a verdict.
- **Sparse enemy anchors.** Many missions give one target; then the "enemy area" is a half-plane
  away from it. Acceptable first cut; Stage 3's free-text question is the fix.
- **`op_class` is coarse.** "One side fields this class" fails when both sides have armour —
  correct behaviour (no verdict), just less useful. Aircraft have no `op_class` at all.
- **Type prior includes hidden/late groups** — allowed for IFF only (MI-7), belief never knows a
  specific hidden group exists. The evaluator reads only the category set.
- **Movement cue from belief only** — group heading from successive sightings, never DCS heading;
  facing is not used (finding 5).
- **Firing at others does not know the target side** — so `firing_visible` raises hostile only on
  an already-enemy verdict, never makes one.
- **Old readings lack `area_picture`** → no area token (E9 behaviour), needs MI `--rebuild`.

### Second-order effect

Unblocks MI-B7 (questions get a consumer); gives BR-2 free text an IFF fact to cite later (Q8);
"believed enemy" becomes available to attack-run and danger logic, which today key on class only.

### Decisions Requiring User Input

**Answered 2026-12-16 (user, verbatim):**
> *U1*
> *- frontline - it's a line, it has start point, possible midway points and end point. Those
>   points can be given by user in any of the supported coordinates. This is players job, to
>   define frontline and/or friendly/enemy areas.*
> *- friendly/enemy areas are polygons or grid squares (that become polygons internally)*
>
> *U2 - player responsibility*
> *U3 - when ground start, WP0 and WP1 and last landing waypoint.*
> *U4 - yes · U5 - yes*
> *U6 - "update, <what> <where> is <IFF>"*
> *U7 - yes*
> *U8 - yes, that is one case where it's important to check and not fire on friendlies*
> *U9 - ok · U10 - yes · map - chart viewer.*
> *continue exploring with me, methods of determining friendly/enemy areas*

**Consequence (main loop):** U1 is **rejected as recommended** — the area picture is not inferred
from anchors; the **player defines** a frontline (polyline, points in any supported coordinate)
and/or friendly/enemy areas (polygons or grid squares). Briefing-text reading is the player's job
(U2), so Stage 4 is dropped. U8 reverses the recommendation: movement deeper into the enemy area
→ **"suspected friendly"**. The "Area picture — the model" section and Stages 1–3 are **superseded
pending explore round 5** (`explore-notes.md`); they stay in place until the amendment replaces
them.

- **U1: Area picture as anchors (nearest-anchor partition) rather than drawn polygons?** —
  recommend: anchors; why: every named source is a point, and a text answer can correct one.
- **U2: Read the briefing text with the model for enemy/front places (Stage 4) now, or later?** —
  recommend: later; why: Stage 3's free-text answer covers it with the pilot as the source, no
  model reading to trust.
- **U3: Own route legs as friendly anchors?** — recommend: only the start point and legs before
  the first attack waypoint; why: an ingress route crosses into enemy ground.
- **U4: Briefed-position match = inside the 1 km circle drawn on the map?** — recommend: yes.
- **U5: Is the area token said even when a verdict is given (e.g. "Enemy BMPs, 2 o'clock, 3 km,
  friendly area")?** — recommend: yes, by the same border/ownship rule; it is the fact that makes a
  verdict near the line checkable.
- **U6: Change-line wording** — recommend *"<what> <clock>, now enemy"* / *"…, now friendly"*.
- **U7: Readback wording for set identification** — recommend *"Copy, <what> <clock> friendly"*;
  unresolved target → existing *"Say again"*; ambiguous → existing follow-resolver line.
- **U8: Armour moving deeper into the enemy area — say "suspected friendly"?** Round 1 states the
  rule; the 2026-11-16 pre-IFF rule (*"never called friendly unless a source says so"*) and
  *"missed enemy is more dangerous"* pull the other way. Recommend: **no verdict, area only**;
  why: the one cue that can call an enemy friendly is the weakest one.
- **U10: Neutral (E8) — when the mission has a neutral area, is "neutral area" enough, or should
  every contact inside it be called neutral?** — recommend: the area token is always spoken for a
  neutral area (not only near its border or when ownship is elsewhere), and the verdict "neutral"
  only from the pilot or a class only the neutral side fields; why: civilians and enemies can share
  types and ground, and the cost of a missed enemy still holds — but the pilot must never fail to
  hear that he is over ground he must not engage.
- **U9: Stage order / cut** — recommend building 1, 2, 3, 5, 6 as the first batch (spoken area and
  verdicts, correctable), then 7, 8, 9; Stage 4 deferred.
