# BL-B12 — Coalition/IFF for contact reports: plan

DCS World video game add-on (Mi-24P), single-player; nothing here touches real hardware.

Architect pass 2026-12-16, performed by the main loop (`/non-agentic-workflow`), session model
Opus. Inputs: `plans/bl-b12-iff/explore-notes.md` (rounds 1–8, verbatim), `alignment.md` (goal
check E1–E12, answers Q1–Q8, plan check), `body-layer/ROADMAP/BL-B12.md`,
`mission-interpreter/ROADMAP/MI-B7.md`.

**Amendment 1 (2026-12-16).** The first version (commit `1c5f144f`) inferred the area picture
from anchor points (own airfields, briefed groups, attack waypoints) by nearest-anchor partition.
**The user rejected that (U1): defining the front and the areas is the player's job.** Explore
rounds 6–8 settled how the player gives them (brief page boxes in the page's grid, Send, the
console retired). Rewritten here: Goal, "Area picture", sources, MI stages, diagrams, decisions.
Unchanged in substance: the verdict evaluator, speech, hostile, voice override, looks. The
original U1–U10 and their answers stay below, verbatim.

**Amendment 2 (2026-12-16)** — U11–U15 answered: explicit entry syntax (`line(…)`, `polygon(…)`,
`area(…)`, bare snail; points are always centre points), hot ground starts get the full MI run, air
starts unchanged. The "A reference is" column of the boxes table is superseded by the "Entry
syntax" table beneath it.

**Amendment 3 (2026-12-16) — every IFF verdict is perceived** (explore rounds 9–11). Stages 5 and 7
as built judge every contact from geometry every poll; the user: *"Petrovich needs to *look at* a
unit to IFF it"*, and hostile = firing at us (or at friendlies, not observable yet), kept into
mission memory. Section **"Amendment 3 — perceived IFF"** below supersedes the "Verdict" diagram's
"every reconcile" and its hostile node, Stage 7's in-reach cue, and Stage 6's hostile wording.

### Goal

Petrovich tells the pilot whose side a contact is on — an **area** from a front and areas **the
pilot gave on the brief page**, and an **IFF verdict** (friendly / enemy / neutral / hostile,
"suspected" when weak) only when something about the unit supports it — never from DCS truth,
never "unknown", leaning enemy when unsure; the pilot can set a verdict by voice and it sticks.
With nothing given, there is no front and no area, and he says nothing about areas (round 6, 6).

### Effort/value (step 1a)

Large: three subprojects (mission-interpreter, body-layer, audio-adapter), nine stages, and MI's
console is retired. Value is high and squarely the copilot's job (identification, `CLAUDE.md`
"Whose job is whose"; IFF ranked second after detection, 2026-11-02). The player-entered front is
**cheaper and more honest** than the inferred one it replaces: no geometry guessing, no model in
the first batch. Stage order is the cut line (U9).

### What already exists (reused, not rebuilt)

| Need | Existing thing | Where |
|---|---|---|
| Grid references in the page's grid | MGRS shorthand (`complete_mgrs`), snail (`complete_snail`, any depth), page grid setting | `mission-interpreter/src/nav_edit/`, `plans/mi-snail-grid/` |
| Page input stored per mission, revisioned | `/missions/{key}/edits/brief|nav` (`store.load_edits/save_edits`, `?since=n`) | `service/server.py`, `service/store.py` (`plans/mi-brief-edit-all/`) |
| Drawing on the chart viewer | "Draw on map" → HQ sheet (`chart_route_sender`) | MI-B10/B12/B13 |
| Drawn areas + lines, colour names | `schema.territory` (`Territory`, `candidate_legend_colours`, `colour_name`) | `mission-interpreter/src/schema/territory.py`, `player_intent/questions.py` |
| Type prior per side (incl. hidden groups, IFF only) | `type_prior: CoalitionTypePrior` | `mission-interpreter/src/filter/type_prior.py` |
| Briefed friendly positions | `BriefingFacts.friendly_ground` (x, y, unit_types) | `schema/briefing_facts.py` |
| Reading to body-layer | `GET /readings/{key}` → `MissionReading.compact_artifact` | `belief/briefing.py`, `belief/mission_reading_client.py` |
| Lift-off edge | `finish_without_answers_key` sent at lift-off | `belief/briefing.py` |
| "Within reach of us" | `threat.envelope_for(ClassificationBelief)` | `body-layer/src/belief/threat.py` |
| Firing at us / visible firing | `Percept.targets_ownship`, `firing_visible` | `body-layer/src/belief/percept.py` |
| Group movement | `Group.movement_state`, `heading_deg`, `heading_confidence` | `body-layer/src/belief/groups.py` |
| "<what> <clock>" target | `CrewConsole._resolve_follow_target` (call it, do not extend) | `body-layer/src/belief/crew_console.py` |
| "that"/"it" | `belief.referent` | `body-layer/src/belief/referent.py` |
| Re-report on change | group delta taxonomy (`last_spoken_signature`) | `groups.py`, `callouts.py` |
| Exact-location looks | `optic_policy` "Priority 4" predicate | `optic_policy.py` ~l.1731 |

Constants grep (step 3a): nothing governs border distance or movement-into-area. Not reused:
`range_bands.CLOSE_RANGE_M` (spoken range band, different question). Reused in spirit:
`chart_route_sender.ALLIED_GROUND_RADIUS_M` (1 km) as the briefed-position radius (U4, answered).

### The area picture — what the pilot gives

All in the brief page's grid setting (MGRS or snail), entered at the top of the page, sent with
**Send**, accepted **on the ground only** (round 7, 5).

| Box | Means | A reference is | Speech effect |
|---|---|---|---|
| **Frontline** | ordered points, start → end (round 5 U1) | a point; a snail square = its centre | splits the ground beside it into friendly / enemy side |
| **Friendly areas** | ground held by own side | a square, or ≥ 3 points = polygon (U11) | "friendly area" |
| **Enemy areas** | *suspected* to contain enemy units (round 7, 1) | same | "enemy area" (area token only) |
| **Known enemy locations** | *known* to contain enemy units (round 7, 1) | same; a 10-digit MGRS point = 1 km circle (U14) | a contact inside → plain **"Enemy"** (twin of a briefed friendly circle) |
| **Neutral areas** | must not be engaged (round 2 D) | same | "neutral area", always said (U10) |
| **Drawn colours** (one row per filled colour the author drew) | *"Red shaded area near Kafr Nubl: [enemy area ▾]"* — enemy area / known enemy location / friendly / neutral / ignore (round 8, 3) | the drawn polygon | as the chosen kind |
| **Drawn lines** (one row each) | *"Line near … : frontline? [yes/no]"* (round 8, 3) | the drawn polyline | as Frontline |
| **Anything else** (free text) | model reads it into the kinds above (round 7, 3) | — | as the kind it was read into (U13) |

**Entry syntax (Amendment 2, U11 answered).** The box says the *kind*; the entry says the *shape*.
One entry per line, or several separated by `;`.

| Entry | Shape | Allowed in |
|---|---|---|
| `line(<p>, <p>, …)` | polyline through the points, in order (≥ 2) | Frontline |
| `polygon(<p>, <p>, <p>, …)` | closed polygon through the points (≥ 3) | every area box, Known enemy |
| `area(<snail>, <snail>, …)` | the union of those snail squares, each at its own depth | every area box, Known enemy |
| `<snail>` alone | same as `area(<snail>)` | every area box, Known enemy |
| `<p>` alone (a point) | 1 km circle (U14) | Known enemy only; refused elsewhere |

`<p>` is a **point** in any supported format (MGRS shorthand, snail): **always its centre point,
never an area** — so `line(CU 1-1-3, CU 3-5-2-1)` runs through the squares' centres. Anything that
does not parse is refused for that entry only, with the reason shown beside the box; the rest of
the box is kept. Snail vs MGRS cannot collide: MGRS needs 5+5 digits, snail is dash-separated keypad
digits (`nav_edit` already tells them apart).

Rules (rounds 5–7):
- **Friendly side of the frontline** = the side holding WP0, WP1 and the landing waypoint (ground
  start, U3). MI decides it at Send and stores it; ambiguous (those points on both sides) → the
  page asks *"Which side is friendly?"* instead of guessing.
- **Hot ground starts get the full MI run** (U12): `briefing.py`'s `run_full = cold and not
  adopted` becomes "ground start (cold or hot) and not adopted". **Air starts stay as they are** —
  no full run, no questions box, no areas (*"instant action"*; Petrobrain is for ground starts).
- **Past the frontline's ends there is no area** (*"no activity is expected"*): a point is on a
  side only when its nearest point on the line is not an end point.
- **Areas beat the line** (round 6, 4); among areas, a known enemy location beats an enemy area,
  and otherwise overlapping different kinds → no area there (U15).
- **Only what the player gave** (round 7, 2): no extension, no fill between areas, no inference.
- **Nothing given → no picture**; no area tokens, no "no front" line (round 6, 6).
- **Distance to the border** = distance to the frontline, or to the edge of the area the contact
  is in, whichever applies — used for the ≤ 2 km area rule (Q1, G).

### Console retired, page carries the questions (round 8)

- Ownship and mission-summary questions **dropped**; `player_intent/console.py` and the console
  path in `service/runs.py` removed. The MI run no longer pauses at `awaiting_answers`: it saves
  the reading and is `done`. MI-B7 closes (its "Done when": Petrovich uses the territory legend).
- `--no-questions` loses its purpose; removed with the console (`run-scripts/` updated).
- Petrovich's "questions waiting" line (`say_questions`) **dropped**; the existing "briefing ready"
  line fires when the reading is done, which is now when the page and its questions box are up
  (round 8, 5).

### Design Overview (diagrams)

**Who owns what.**

```mermaid
flowchart LR
  subgraph MI[mission-interpreter · on the ground]
    miz[.miz] --> page[Brief page: questions box at top<br/>frontline · areas · known enemy · neutral<br/>drawn colours/lines · free text]
    pilot((Pilot)) -- types, Send --> page
    page -- grid refs → coordinates,<br/>friendly side from WP0/WP1/landing --> ap[Area picture<br/>edits doc 'areas', revisioned]
    ap --> sheet[Draw on map: areas sheet] -. pilot checks .-> pilot
    miz --> prior[Type prior per side] & fg[Briefed friendly ground]
  end
  ap -->|GET areas ?since=n<br/>until lift-off| BL
  prior & fg -->|GET /readings| BL
  subgraph BL[body-layer · in flight]
    area[area_of · border distance] --> iff[IFF evaluator<br/>pure, per contact]
    cues[Belief: class · group motion · firing] --> iff
    ovr[Pilot verdicts] --> iff
    iff --> speech[Report tokens + update line]
    iff --> looks[Exact-location looks]
  end
  voice[audio-adapter:<br/>set identification ...] --> ovr
```

**Verdict** (per contact, every reconcile; strongest cue first):

```mermaid
flowchart TD
  start([contact]) --> p{pilot set a verdict?}
  p -- yes --> pv[pilot's stands<br/>contradicting cue → said once, not applied]
  p -- no --> fire{firing at us?}
  fire -- yes --> H[enemy · hostile]
  fire -- no --> ke{inside a known<br/>enemy location?}
  ke -- yes --> E[enemy]
  ke -- no --> bf{inside a briefed<br/>friendly circle?}
  bf -- yes --> en{enemy-only class or<br/>enemy-like movement?}
  en -- yes --> sef["suspected enemy, friendly position" (Q5)]
  en -- no --> F[friendly]
  bf -- no --> ty{class fielded by<br/>one side only?}
  ty -- yes --> T[that side]
  ty -- no --> mv{armour moving deeper<br/>into one area, near the front?}
  mv -- into friendly --> SE[suspected enemy]
  mv -- into enemy --> SF[suspected friendly (U8)]
  mv -- no --> none[no verdict — area only]
  E & T & SE & SF & F --> mix{group members disagree<br/>or straddles a border?}
  mix -- yes --> none
  mix -- no --> hz{enemy and in reach,<br/>or seen firing?}
  hz -- yes --> H2[hostile]
  hz -- no --> out([verdict])
```

**Spoken**: verdict word ahead of the type; `, <side> area` when the contact is ≤ 2 km from a
border or in a different area from ownship (always for neutral); change → *"Update, <what>
<where> is <IFF>"* (U6); enemy↔hostile silent (Q4).

### Affected Modules / Files

mission-interpreter
- `src/schema/area_picture.py` (new) — `Frontline(points, friendly_side)`, `AreaShape(kind,
  outline, source)`, `AreaPicture(frontline, areas)`; parse of the boxes via `nav_edit` inputs;
  side resolution from WP0/WP1/landing. Pure code, every coordinate `math.isfinite`-checked.
- `src/service/server.py`, `store.py` — `EditDoc` gains `"areas"`: `PUT /missions/{key}/edits/areas`
  (validated; per-line refusals returned to the page), `GET …?since=n`; refused after lift-off
  (`finish` received). 
- Brief page (`schema/pilot_brief_page.py` + static page) — questions box at top, drawn-colour and
  drawn-line rows, free-text box, Send; "Airborne — areas locked" after lift-off.
- `src/service/chart_route_sender.py` — "areas" sheet: frontline, area outlines by kind/colour.
- `src/player_intent/` — console and ownship/narrative/legend questions removed;
  `schema.territory` stays (drawn shapes feed the rows).
- `src/service/runs.py`, `service/__main__.py`, `run-scripts/run-mission-interpreter.sh` — no
  console, no `awaiting_answers` pause, no `--no-questions` (also `launcher/src/launcher/services.py`,
  which runs MI with it today — a fourth subproject touched, comment and argument only).
- `src/synth/` — Stage 3: free-text box → kinds.
- `mission-interpreter/ROADMAP/MI-B7.md` — closed by Stage 1.

body-layer
- `src/belief/mission_reading_client.py`, `briefing.py` — poll `edits/areas?since=n` while on the
  ground, last fetch at lift-off; drop `say_questions`.
- `src/belief/mission_phase.py` — parse `type_prior`, `briefing_facts.friendly_ground` from the
  compact artifact (absent = none, malformed = fail loud).
- `src/belief/area_picture.py` (new, leaf) — `area_of(x, z)`, `border_distance_m(x, z)`,
  `in_known_enemy(x, z)`.
- `src/belief/iff.py` (new) — `IffBelief`; state params (cue queries over belief) and one
  `evaluate_iff` "when" function, apart from the speech action.
- `src/belief/contacts.py` (or a side store keyed by contact id — Implementer picks after grepping
  construction sites), `speech.py`, `callouts.py`, `groups.py`, `utterance.py`, `crew_console.py`,
  `optic_policy.py`, `tuning.py` → `config/defaults.toml`.

audio-adapter
- `src/vocabulary.py`, `rule_patterns.py`, `command_matcher.py` — `set identification <what>
  <where> is friendly|enemy|neutral`, same structured shape as `follow`.

### Implementation Plan

**Stage 1 — MI: the questions box and Send (fixed boxes + drawn rows).** Page box, the entry
syntax (U11), side resolution, `edits/areas` store and endpoints, ground-only acceptance; console
and dropped questions removed; run no longer pauses. Tests: every syntax row, snail at depths 1–4
and MGRS shorthand as points; `area(...)` of mixed depths; a point refused outside Known enemy; a
refused entry is reported and nothing else in that box is lost; friendly
side on both sample missions; ambiguous side → page asks; a Send after `finish` is refused.

**Stage 2 — MI: show it.** Drawn **only when the pilot presses "Draw on map"** (U13 correction);
Send never draws. "Draw on map" areas sheet (frontline + outlines by kind in their
colours, known enemy locations distinct), and the page lists what was accepted.

**Stage 3 — MI: free-text box.** Model (existing `synth` Ollama client) reads the box into the
same kinds; result shown in the page's accepted list (U13, corrected below) — **not** drawn on the
map by itself; never counted unless it parsed into a kind with valid grid references.

**Stage 4 — body-layer: get it.** Poll `edits/areas` while on the ground (revision-keyed), final
fetch at lift-off; "briefing ready" as now, `say_questions` removed; full MI run on hot ground
starts too (U12); parse type prior and friendly ground.

**Stage 5 — body-layer: belief.** `area_picture.py`; `iff.py` evaluator per the diagram;
`IffBelief(verdict, strength: plain|suspected, basis, pilot_set, since_sim)`; group unanimity /
straddle (Q2). `belief_truth_log` gains the verdict beside DCS truth so a sortie can score it.

**Stage 6 — body-layer: speech.** Verdict word; area token by the area rule (Q1, G, U5, U10);
"suspected" (Q6, U8); *"suspected enemy, friendly position"* (Q5); *"Update, <what> <where> is
<IFF>"* (U6). Never "unknown".

**Stage 7 — hostile.** Enemy AND (ownship inside `envelope_for` reach from ownship now; or
`targets_ownship`; or `firing_visible`). Firing at us also makes a no-verdict contact enemy·hostile.
Not a change-called verdict (Q4). Fighters → `[[BL-B163]]`.

**Stage 8 — voice override.** audio-adapter rule → handler; target by referent or
`_resolve_follow_target`; readback *"Copy, <what> <clock> <IFF>"* (U7); `pilot_set` on every
member contact, persists by contact id; evidence against → one line, verdict unchanged (Q3).

**Stage 9 — looks.** Believed enemy (any strength, or hostile) joins the exact-location predicate.

First batch (U9): **1, 2, 4, 5, 6**; then 3, 7, 8, 9.

### Co-moving Fields

`verdict` is written internally (evaluator) and externally (pilot), and `last_spoken_verdict` moves
with it. The Implementer builds the final table by grepping every construction site of
`IffBelief` and its carrier.

| Field | Written by | Transition | Must hold after |
|---|---|---|---|
| `verdict`, `strength`, `basis` | evaluator | reconcile with new cue | recomputed unless `pilot_set` |
| `pilot_set` | pilot command | set identification | `True`; `verdict` = pilot's; `last_spoken_verdict` = pilot's (readback is the announcement) |
| `verdict` | evaluator | reconcile while `pilot_set` | unchanged; a contradicting cue spoken once (`contradiction_spoken_for`) |
| `last_spoken_verdict` | speech | report/update line spoken | equals the verdict spoken |
| all | association merge | merge | `pilot_set` survives if merged contacts agree; disagree → neither, nothing spoken, logged |
| all | area picture revision (on ground) | new `areas` revision | non-pilot verdicts recomputed next reconcile; no update line for a change caused only by the revision before lift-off |
| all | mission reset | new mission | cleared |

### Constants (`tuning.py`, rendered in `defaults.toml`)

| Constant | First cut | Source |
|---|---|---|
| `IFF_AREA_BORDER_SPEAK_M` | 2000 m (1000–5000) | user, round 3 G: *"<= 2km, configurable"* |
| `IFF_BRIEFED_POSITION_MATCH_M` | 1000 m (300–3000) | U4 answered: the 1 km circle the pilot is shown |
| `IFF_MOVEMENT_FRONT_BAND_M` | 10 000 m (2–30 km) | stated first cut: "near frontline" (round 1) |
| `IFF_MOVEMENT_MIN_HEADING_CONFIDENCE` | 0.7 (0.3–0.95) | stated first cut over `heading_confidence` |
| `IFF_MOVEMENT_DEEPER_MAX_ANGLE_DEG` | 60° (20–80) | stated first cut: heading within this of the border normal |
| MI: known-enemy point radius | 1000 m | U14, symmetry with U4 (plain constant, no loader outside body-layer) |

### Risks & Unknowns

- **Free text read by a model** (Stage 3) can misread a place — mitigated: it must yield valid grid
  references and is shown back on the page; it is not in the first batch.
- **Snail square as a frontline point** uses its centre; a depth-1 square (~33 km) is a coarse
  point. The pilot's choice (*"increasing precision, or larger area"*).
- **`op_class` is coarse**; aircraft have none (`[[BL-B163]]`).
- **Type prior includes hidden/late groups** — IFF only (MI-7); the evaluator reads only the
  category set.
- **Movement cue from belief only**; facing not used.
- **`firing_visible` does not know the target side** — raises hostile only on an existing enemy.
- **Hot starts get a full run from this item** (U12) — a model run (minutes) now also starts on a
  hot ground start; the "briefing ready" line and the MI give-up timer were only ever exercised on
  cold starts. Air starts unchanged: an IFF test card must be a ground start.
- **Removing the console** touches `runs.py`'s questions bookkeeping (`QuestionsOutcome`,
  `pending_questions`) and the stored reading's `questions` field — Implementer greps every reader.

### Second-order effect

Closes MI-B7. Gives BR-2 free text an IFF fact to cite later (Q8). "Believed enemy" becomes
available to attack-run and danger logic. In-flight front changes (round 6, 7: *"later"*) would
reuse the same `edits/areas` doc with the ground-only gate lifted.

### Amendment 3 — perceived IFF (2026-12-16)

Inputs: `explore-notes.md` rounds 9–11 (verbatim). Built on `feature/bl-b12-iff` before DoD
(round 10, 4).

**What changes, in one line each.**
- **A verdict is judged when Petrovich sees the unit** — any percept recorded for that contact this
  poll, by eyes or optics (round 11, 1) — **and then held** as belief. A contact not seen this poll
  keeps what he last judged. Today's per-poll evaluation of every contact goes.
- **Hostile = seen firing**, from perception's own firing flags, nothing else (round 10, 1–2):
  firing at us (`firing_targets_ownship`) → enemy · hostile, whatever was believed; firing not at us
  (`firing_visible`) → hostile only on a contact already believed enemy; otherwise no change (the
  collector knows only "at us or not", `perception/emitters.py`). `_cue_in_reach` is **removed**;
  "tracking us" deferred (not observable).
- **Hostile is never spoken** (round 11, 3): a firing gives the existing firing report
  (`CONTACT_FIRING_SEEN`) only. A verdict that changed *because of* firing is not announced either —
  the firing report is the announcement.
- **Hostile sticks** for the contact's life and **goes to mission memory as hostile** when the
  contact is lost (round 11, 4); a later look does not clear it. Only the pilot's voice side
  replaces it.

**Design Overview (diagrams).**

Who owns what — perception is the source, IFF holds belief:

```mermaid
flowchart LR
  subgraph P[perception · this poll]
    eye[eyes / optics percept] --> rec[ContactStore.record]
    fire[firing percept<br/>at us · seen firing] --> rec
  end
  rec -- "contact seen this poll" --> judge[IFF judge<br/>cues for seen contacts only]
  ctx[area picture · type prior ·<br/>briefed friendly · group motion] --> judge
  judge --> held[(held IFF belief<br/>per contact, ContactStore)]
  pilot[voice: set identification] --> pset[(pilot side<br/>ContactStore.pilot_iff)]
  held & pset --> group[group combine<br/>+ pilot side wins]
  group --> facts[iff_facts]
  facts --> speech[reports · update line]
  facts --> looks[exact-location looks]
  held -- "contact lost" --> mm[(mission memory<br/>lost entry + IFF)]
```

When a contact is seen:

```mermaid
flowchart TD
  seen([percept for contact this poll]) --> fu{firing at us?}
  fu -- yes --> H[enemy · hostile<br/>silent; firing report said]
  fu -- no --> fv{seen firing and<br/>held/judged enemy?}
  fv -- yes --> H2[hostile, silent]
  fv -- no --> wasH{held hostile?}
  wasH -- yes --> keep[keep enemy · hostile]
  wasH -- no --> cues[judge from cues<br/>Stage 5 order, unchanged]
  cues --> hold[hold the result<br/>incl. no verdict]
  notseen([no percept this poll]) --> unchanged[held belief unchanged]
```

**Stages (second batch, continued).**

**Stage 10 — held, perceived verdict.** `ContactStore` gains the held belief by contact id (beside
`pilot_iff`, mission-scoped, `reset_for_new_mission` clears it). Per poll, only contacts with a
percept recorded this poll are judged (`_evaluate_side` unchanged as the cue order) and their held
entry replaced — except a held hostile, which stays. Firing rules as above. Group combination and
the pilot override then run over held beliefs, as now; **group mates take the group's verdict but
not `pilot_set`/`contradicted_by`** (fixes the item passed to Reviewer, `security-review.md` second
batch). `_cue_in_reach` and `evaluate_iff`'s `ownship` parameter removed. Tests: a contact not seen
keeps its verdict when its cue changes (area revision, moved into a known-enemy circle unseen);
seen again → re-judged; firing at us on a no-verdict contact → enemy·hostile; firing seen on a
believed enemy → hostile, on a no-verdict/friendly → unchanged; hostile survives a later look
whose cues say friendly; pilot side replaces hostile.

**Stage 11 — speech.** `speech._iff_lead` loses "Hostile"/"Suspected hostile" (says "Enemy"); a
verdict change whose basis is firing updates `_told_iff` silently (no *"Update …"*). Tests through
the real scheduler: firing at us from a no-verdict truck → firing report, no update line, no
"hostile" anywhere.

**Stage 12 — mission memory.** The lost-contact entry (`admission._write_lost_entry`,
`[[BL-B112]]`) records the contact's last combined IFF (see "Plan check fixes" below) — verdict, strength, hostile, pilot-set — as a new
optional payload field; `SCHEMA_VERSION` 2 → 3, decode of older entries gives `None`. No readback
wording here (the kneeboard readback `[[BL-B115]]` can use it later). Tests: lost hostile →
entry carries hostile; lost no-verdict → no IFF; schema-2 entry still decodes.

### Co-moving Fields (Amendment 3)

Construction/write sites to grep: `IffBelief(` in `belief/iff.py`, `pilot_iff[`, the new held map,
`_told_iff`, `_told_contradiction`.

| Field | Written by | Transition | Must hold after |
|---|---|---|---|
| held IFF (per contact) | judge (internal) | percept this poll | re-judged, **unless** held hostile (kept) |
| held IFF | judge | no percept this poll | unchanged |
| held `hostile` | judge | firing at us / seen firing on believed enemy | `True`, verdict `enemy`; never cleared by a look |
| `pilot_iff` | pilot command | set identification | pilot's side wins over held (incl. hostile) for display and speech; held kept underneath, so `contradicted_by` still works |
| `_told_iff` | speech | verdict change with basis firing | set to the new key, nothing said |
| held IFF, `pilot_iff` | association merge | merge | same rule as `pilot_iff` today; hostile if either side was hostile |
| last combined IFF | contact lost | `CONTACT_LOST` | written to the lost entry before the contact is pruned; hostile → entry always written (plan check fixes) |
| all | mission reset | new mission | cleared |

**Constants:** none new (step 3a grep: "seen this poll" is the store's own percept record, no
window).

**Risks.** (1) Ground start: the areas arrive before any contact is seen, so nothing is judged
against a stale picture; an in-flight picture change (later work) would re-judge only on the next
look — intended. (2) A contact seen only by its firing (not visible) is still a percept, so firing
at us marks it even unseen — round 10, 2 says *"immediately"*. (3) Perf: cues now run only for
contacts seen this poll — cheaper than the measured 7.6 ms at 150 contacts.

**Second-order.** Kneeboard readback (`[[BL-B115]]`) and BR-2 can cite "hostile" from memory;
"firing at friendlies" (spoken "hostile") waits for the collector resolving a shot's target side
(`[[BL-B165]]`).

**Plan check fixes (2026-12-16, `alignment.md` "Plan check — Amendment 3").**
- **What goes to mission memory is what Petrovich believed, as the pilot heard it**: the
  contact's last **combined** belief (after group combination and the pilot's side), not its own
  held judgement. A truck that only took its column's verdict, or whose column-mate fired, holds
  nothing of its own. Stage 10 therefore also keeps the last combined result per contact in
  `ContactStore` (`iff_facts` as last computed), and Stage 12 reads that.
- **A hostile contact always gets its lost entry**, as air defence already does
  (`_write_lost_entry`'s "always, no floor"). Otherwise a unit seen only by its firing at us never
  cleared the first-entry floor and would leave no trace (round 11, 4: *"it should go to mission
  memory and stay as hostile"*). Stage 12 test: a contact whose only percept was firing at us →
  lost entry with hostile.
- "Firing at friendlies" (the spoken "hostile") and "tracking us" are filed as `[[BL-B165]]`.

**Answered 2026-12-16 (user, verbatim):** *"continue as recommended"* — U16 keep the contradiction
line; U17 the pilot's side wins, hostile kept underneath; diagrams approved; contradiction wording
*"Check identification, truck 2 o'clock looks enemy."* stands; security low finding accepted (A).

**Open (Amendment 3) — now answered:**
- **U16: Contradiction line on firing.** The pilot set a truck *friendly*; it then fires at us. Its
  held belief becomes enemy·hostile, so the existing one-time *"Check identification, truck
  2 o'clock looks enemy."* would be said **as well as** the firing report. Recommend: keep it —
  the one case where the pilot's own side is about to get him shot at.
- **U17: Hostile after the pilot's side.** Pilot sets a hostile unit *friendly* — recommend: pilot
  wins (as Stage 8), hostile kept underneath for memory and the contradiction line.

### Decisions Requiring User Input

**Answered 2026-12-16 (user, verbatim) — first version's U1–U10:**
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

For the record, what each was asked (first version): U1 anchors vs drawn polygons (→ player
defines); U2 model reads briefing text (→ player's job; dropped); U3 which route points are
friendly (→ WP0, WP1, landing WP on a ground start — now the frontline's friendly side); U4
briefed position = 1 km circle; U5 area token also with a verdict; U6 update wording; U7 readback
*"Copy, <what> <clock> <IFF>"*; U8 "suspected friendly" from movement (→ yes); U9 first batch;
U10 neutral area always said.

**Answered 2026-12-16 (user, verbatim) — Amendment 1's U11–U15:**
> *U11 - to make it obvious and clear use: "line(<points>)" "polygon(<points>)" "area<snail>",
> where point is point in any coordinate/grid format, but handled as (center) point not area.
> "area(<snail>,<snail>)" marks all those snaill squares as that area. Single "<snail>" defaults to
> same as "area(<signle snail>)".*
> *U12 - hot ground start - do run MI properly. Air start - leave as is, this is a "instant action"
> mission type, Petrobrain is intended for ground start missions primarily.*
> *U13 - yes · U14 - yes · U15 - yes*

**U13 corrected 2026-12-16 (user, verbatim):** *"free text is applied straight away and shown on
the page and the map -> change: shown on briefing page, not automatically on map. Drawing on map
from briefing *requires* use to press button."* — so **nothing in this item draws on the chart
viewer except the "Draw on map" button** (Stage 2); Send and the free-text reading update the page
only.

Applied in **Amendment 2** below. The questions as asked follow, for the record.

**Open (Amendment 1) — now answered:**
- **U11: Area box syntax** — recommend: one area per line; a line with **one** reference = that
  square (or, for a 10-digit MGRS point, refused in area boxes, a 1 km circle in Known enemy); a
  line with **three or more** = polygon through them in order; two = refused with a reason. Why:
  lets `CU 5` and a drawn-out polygon share a box without a separate syntax.
- **U12: Hot and air starts.** Today they get no full MI run, so no questions box. Recommend: the
  box and Send work for **hot starts** too (on the ground); for **air starts**, Send is accepted
  until the first reading is fetched plus a short grace, and the frontline's friendly side is
  taken from WP1 and the landing waypoint. Why: probes are flown from air start
  (`project_probes_flown_air_start`), and IFF could otherwise never be flown from one.
- **U13: Free-text box** — recommend: what the model reads is applied straight away and shown in
  the accepted list and on the sheet (Send again to correct). Alternative: filled into the fixed
  boxes for a second Send before it counts.
- **U14: Known enemy location given as a point** (10-digit MGRS) — recommend: a 1 km circle, the
  twin of the friendly circle (U4).
- **U15: Overlapping areas of different kinds** — recommend: known enemy beats enemy area; any
  other overlap → no area there, and the page warns at Send. Why: only what the player said.
