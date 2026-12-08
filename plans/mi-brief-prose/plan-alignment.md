# MI-8 plan check — the pilot's brief as a LAN page

Context: Petrobrain is a hobby add-on for the DCS World flight-simulation video game; everything
here concerns simulated game systems, nothing real.

Checked against `plan.md` at `e1d3b994` (includes the main-loop amendment "attack tasks within the
bubble count as operating in the area", 2026-12-08) and `alignment.md`'s goal check (verdict
CONCERNS, E1–E14), with `explore-notes.md`'s "Goal check answers" section (2026-12-08) read as the
authoritative, overriding word on every open question `alignment.md` raised — per the task's own
framing and per `docs/BEHAVIOUR_ALIGNMENT.md`. Only one amendment exists on this plan, so the
whole-plan interaction check (triggered at ≥2 amendments) does not apply yet.

## Plan check — 2026-12-08

**Verdict:** CONCERNS

| expectation | stage | status |
|---|---|---|
| E1 (section order + images beside) | Stage 6 (`pilot_brief_page`/`index.html`) | met — JSON key order (`mission_summary, flight, loadout, threat, allied_flights, comms, nav_table, ndbs, weather, departure, radio_presets, images`) matches `alignment.md` E1 exactly |
| E2 (Mission: task-relevant story only) | inherited from MI-7's `narrative` (not rebuilt here) | met, unchanged — this plan's own "Prior work check" says so explicitly |
| E3 (Task: text else editor setting) | inherited from MI-7 | met, unchanged |
| E4 (file over prose; true courses, MGRS last, ETA kept) | Stage 6 (`NavLeg.to_mgrs`, nav_table) | met |
| E5 (every number read/copied, never model-produced; comms/NDB own blocks) | Stages 2, 5, 6 | met — `threat_line`/`short_weapon_name` are table/regex-driven, never a model guess; comms/NDB blocks pass through from the author's text as MI-7 already does |
| E6 (believable threat categories, no exact types/counts) | Stage 2 (`threat_line.py`) | met |
| E7 (no hidden/late enemy *position*; coarse enemy *type* is ordinary intelligence) | Stage 2 | met, **narrowed by the explore notes' own later answer (Q1, 2026-12-08)**: the goal check's E7 as first written (and its Finding 1) assumed hidden/late-activation enemy units must stay out of the Threat categories entirely; the user's own later answer says type-level knowledge from hidden/late units is ordinary intelligence and only position/count must stay hidden. Stage 2 correctly implements the *later* answer (built from **every** enemy `CoalitionTypePrior`, never counts or positions) — not a Finding, a correctly-applied override, but worth the orchestrator knowing `alignment.md`'s Finding 1 and Question 1 are now stale text sitting next to the answer that supersedes them. |
| E8 (allied flights: relevant only, with editor-task label) | Stage 3 (relevance), Stage 4 (grouping/label) | met, **narrowed the same way**: `alignment.md`'s E8 says the mission "yields the Mi-8 pair 21+252 and nothing else" — that line was written before Q3's answer (*"if they operate within the player bubble range ... count them in"*), which the main-loop amendment then implemented (Su-25 attack task now also counts as "operating in the area"). The plan correctly follows the newer answer; `alignment.md`'s "and nothing else" is simply superseded wording, not a contradiction to chase. |
| E9 (target named only when fixed) | Stage 4 | met — `category == "static"` test, known vehicle-category gap named in Risks, not guessed around |
| **E10 (own-side ground units on the route appear, e.g. "BTR-82A group PAN beside WP1, MGRS")** | **none** | **missing** — see Finding 1 |
| E11 (short weapon names) | Stage 5 | met |
| E12 (briefing images: own side, `l10n/DEFAULT` only, pictures, no image inference) | Stage 1, Stage 6 | met |
| E13 (unit-type set is IFF-only, never a belief of existence) | not touched by this plan | met, inherited — nothing in this plan writes to Petrovich's belief store; `threat_line`/`has_manpads` stay page-rendering-only |
| E14 (edit seam kept open) | Invariants section, named explicitly | met |

### Findings

1. **E10 — own-side ground units on the route have no stage, no field, and no mention anywhere in the plan** — lens: traceability
   - Assumption: the plan's "Prior work check" claims this plan's job is "almost entirely to render and filter data MI-7 already produces" — but MI-7's own `briefing_facts.py` (checked directly against `e1d3b994`) has no ground-unit field at all; `grep`ing the plan for "ground unit", "PAN", "BTR" returns nothing.
   - In the sim: the pilot would open the page and see the allied-flights table and the threat line, but never "BTR-82A group PAN beside WP1" — a feature the user explicitly approved in Mock 3 (*"this is good addition"*) and which `alignment.md` wrote up as E10, citing MI-7's own-side rule.
   - The pilot would see: a page that silently dropped an approved line item, with no Risk entry or deferral to explain why.
   - Grounded in: Mock 3 (explore-notes.md), alignment.md E10, and a direct grep of both the plan and the existing `briefing_facts.py` tree at the plan's own commit.
   - Suggests: this needs its own small stage (a `FriendlyGroundUnit` fact + a page row), or, if the Architect judges it in scope for a later milestone, an explicit deferral naming that milestone — silence is the one shape this role is told to treat as a finding regardless of severity.

2. **Citation to a "mock 9" that does not exist in `explore-notes.md`** — lens: traceability
   - The plan cites "mock 9's accepted layout" three times (diagram comment, Stage 6 prose, Affected Modules) for the two-column brief/images layout. `explore-notes.md` only runs to "Mock 7"; the actual two-column request is under "Mock 6: briefing images beside the text" (*"Make the page two-column. Left side the briefing text, right side images from miz file."*).
   - This doesn't change what gets built — Mock 6's content matches what Stage 6 describes — but it is a citation a later reader (or the Implementer, reading "mock 9" and finding no such heading) would trip on, and this project's own memory (`feedback_briefs_quote_the_plan`) flags exactly this kind of drift between a brief's wording and what the record actually says.
   - Suggests: fix the citation to "Mock 6" before Implementer dispatch; no behavioural consequence otherwise.

### Questions for the user

- None beyond the plan's own U1–U4, which are the Architect's legitimate open decisions (MANPADS vocabulary, the bubble-radius literal's provenance, the altitude-ceiling value *and* its ASL/AGL treatment, the fixed-target gap) and are already surfaced in `plan.md` "Decisions Requiring User Input" for the orchestrator to ask. This check adds one new item: **should E10 (friendly ground units on the route) get its own stage in this plan, or an explicit deferral to a named milestone?** — it is currently neither.

## Re-check (3eabe1bf)

Checked `plan.md` at `3eabe1bf` against `480b281e` (the version this role last checked). Two things
changed in the amendment: a fix to Finding 2's "mock 9" citation, and a new Stage 4 addition closing
Finding 1 (E10). `gq.sh "friendly ground units on the brief page"` was queried first — nothing in
the graph documents a friendly-ground-unit page field anywhere else in the project, and a direct
`git show 3eabe1bf:mission-interpreter/src/schema/briefing_facts.py | grep -i ground` still returns
nothing — confirming the gap Finding 1 named was real and that this stage is genuinely new, not a
rebuild of something that already existed.

**E10 closure, checked against the user's own words.** Mock 3 (`explore-notes.md` line 97): *"BTR-82A
group "PAN" beside WP1, 37S BV 314 505": "this is good addition"*. The new Stage 4 paragraph
produces exactly this shape — *"Friendly ground: <type> group "<name>" beside WP<n>, <MGRS>"* — with
no unit count, matching the mock's own line (which carries no count either). `relevant` is computed
with the same bubble-radius geometry helper Stage 3 already built (no new geometry mechanism), and
the source set is "every own-side `vehicle`/`ship` group MI-7's crew-available filter keeps (own
side, not late activation)" — this is exactly E10's own stated rule, carried over from `alignment.md`
verbatim (*"under MI-7's own-side rule (hidden-on-map: known; late activation: not there yet)"*):
hidden-on-map own units are included, late-activation own units are excluded. Checked `Group.category`
exists as a parsed field (`mission-interpreter/src/miz/tree.py` line 96) at this commit, so the
`vehicle`/`ship` category test the new paragraph relies on is not invented. The test case named
(CSAR's "PAN" relevant/named WP1; "SAA" kept but not relevant) matches the two-tier "kept as data,
shown only if relevant" posture the rest of the plan already uses for flights — same shape, not a
new filtering idea. **E10: now met, Stage 4.**

**Citation fix, checked.** The new text reads "the accepted mock's layout (artifact version 9; notes
'Mock 6' onward)" in both places the old "mock 9" text appeared (Affected Modules and Stage 6 prose;
the Design Overview's diagram comment was not part of this diff but doesn't carry the citation
itself). This resolves Finding 2 correctly: it keeps the information the "9" carried (the artifact
revision the user actually approved) while pointing a reader at the real `explore-notes.md` heading
("Mock 6") instead of a non-existent one. No remaining drift between the plan's citation and the
notes.

**Whole-plan check: not yet triggered.** This plan has had exactly **two** amendments since Architect
first wrote it: (1) the main-loop amendment widening "operating in the area" to attack-task
waypoints (first checked at `e1d3b994`, already in the table above as part of E8's "narrowed"
status), and (2) this E10/citation amendment (`3eabe1bf`). The rule in `docs/BEHAVIOUR_ALIGNMENT.md`
triggers the whole-plan interaction check "before every flight card for a plan that has had two or
more amendments since the last whole-plan check" — two now stand, so it is run here rather than
deferred again.

**Interaction table:**

| amendment | earlier decision/mechanism it touches | meaning changed? | finding |
|---|---|---|---|
| Attack-task-as-"operating in area" (Stage 3, `is_relevant_flight`'s `ORBIT`/operating-in-area branch) | Stage 3's own altitude-ceiling branch (`_LOW_ALTITUDE_CEILING_M`, U3); the relevance test's overall shape (4 independent OR branches) | No — it adds a **fifth, separate** OR branch (orbit/attack-task, altitude ignored) alongside the existing "low and in area" branch (altitude checked). The altitude ceiling's own meaning is untouched: it still gates only the "plain transit leg" branch, exactly as before. The new branch is reached only by a different, named task-type test (`Orbit`/`AttackGroup`/etc.), not by relaxing the altitude test itself. |
| Friendly-ground-units stage (Stage 4, new `FriendlyGround`/`friendly_ground`) | the bubble-radius geometry helper (`PLAYER_BUBBLE_RADIUS_M`, U2) that Stage 3 built first | No — it's a **second consumer** of the same helper, with its own, simpler relevance test (position-only, no task-type or altitude branch at all, since a ground unit's "task" and "altitude" aren't the geometry this fact cares about). It doesn't add a branch to Stage 3's function, touch `_LOW_ALTITUDE_CEILING_M`, or change what "relevant" means for a flight. |

**Is there a BL-16-shaped combination?** No. The BL-16 upset came from two amendments that shared one
*protective* mechanism (the terrain branch) and together removed its only cap, so a routine climb got
read as an unlimited ground-avoidance need. Here the two amendments touch **different fields**
(`FriendlyFlight.relevant` vs. the new `FriendlyGround.relevant`) computed by **different functions**,
sharing only a geometry *helper* (point-to-polyline distance + a radius constant), not a shared
branch or a shared cap. Widening the attack-task branch doesn't make the ground-unit test any more or
less permissive, and adding ground units doesn't touch the flight relevance test's altitude ceiling.
Neither amendment removes a cap from a mechanism the other amendment also writes to.

**Concept-name check.** "Relevant" (on both `FriendlyFlight` and the new `FriendlyGround`) still means
exactly what E8/E10 describe: operating near the player's own route or destination, by one of a
small, named set of geometric/task tests — never a protective or safety concept, so the "sane values,
always" ranking (aircraft limits > protective need > routine profile) doesn't apply here; this plan
doesn't control the aircraft, it renders a briefing page. No concept was stretched to take on an input
it wasn't named for.

**Verdict for the re-check: CONCERNS → both open items now closed.** E10 is met (Stage 4), the
citation is fixed, and the whole-plan interaction check finds no cross-amendment problem. Nothing in
this re-check reopens U1–U4 (the Architect's own open decisions), which remain for the orchestrator to
ask as before.

**Revised verdict: ALIGNED.**

### Questions for the user

- Carried from before: U1–U4 in `plan.md` "Decisions Requiring User Input" (MANPADS vocabulary,
  the bubble-radius literal's provenance, the altitude-ceiling value and its ASL/AGL treatment, the
  fixed-target gap) — Architect's own open decisions, unaffected by this amendment.
- No new question from this re-check.
