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
