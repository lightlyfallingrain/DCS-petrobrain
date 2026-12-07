# Mission reading from the briefing — plan check

Context: Petrobrain is a hobby add-on for the DCS World flight-simulation video game; everything
here concerns simulated game systems, nothing real.

## Plan check — 2026-12-07

**Verdict:** CONCERNS

Checked `plans/mi-briefing-reading/plan.md` (amended 2026-12-07, commit `adf878b9`, U1–U4) against
the goal check's E1–E10 and open assumptions in `plans/mi-briefing-reading/alignment.md`, and
against the decisions in `plans/mi-briefing-reading/explore-notes.md`. One amendment since the
original plan — below the whole-plan-check trigger (2+ amendments), so this is the ordinary
per-amendment trace, with explicit attention to how U1–U4 interact with the unamended stages.

### Expectations

| expectation | stage | status |
|---|---|---|
| E1 (brief shape, sections, callsigns kept) | 4, 7 | met — Stage 7's own test diffs the rendered brief line-by-line against the user's worked example (which includes "callsign 800"), so the exact shape is a test gate, not just prose |
| E2 (facts by code, nav table true/marked, author headings untouched, wind from-bearing) | 4, 5 | met |
| E3 (no hidden-unit hints, no other-side text, no hidden drawings) | 1, 2, 5, 6 | met |
| E4 (legend question only, no "is that real" questions) | 1, 6 | met |
| E5 (own-coalition units known, in brief where relevant + Petrovich's data) | 2, 4, 5 | met, with a disclosed gap: Stage 5's prose is not cross-checked against Stage 2's own-side groups (Risks; accepted via U3) |
| E6 (enemy/neutral positions: prose only until fog-of-war stage) | 2, 8 | met — Stage 8 states the interim rule explicitly and names Stage 2 as its structural enforcement |
| E7 (Petrovich holds labelled friendly/enemy/neutral territory from the drawings; no drawing/no legend → no territory) | 6 | **contradicted** — see Finding 1 |
| E8 (coarsened per-coalition type set, shared types give no lean) | 3 | met |
| E9 (Flaming Aleppo reads as well as Rescue Angels; red task no longer dropped) | 5 | met — explicit test |
| E10 (no noise place names, e.g. "SG"→"Asgata") | 7 | met, not stated — Stage 7's fixed template has no path to `important_locations`/`key_locations` at all, which is where that noise came from pre-plan (confirmed: `service/briefing_text.py`'s current generic key-value dump is what rendered it; the new template reads only `BriefingFacts`/`BriefingNarrative`). The plan never names this as the fix for E10; it is a side effect of the redesign, not a credited one |

### Open assumptions / decisions (explore-notes, resolved 2026-12-07)

| decision | stage | status |
|---|---|---|
| Text fields: situation + own side's task only | 5 | met |
| Own-side hidden units: position known, types count | 2, 3 | met |
| "Hidden" means both `hidden on map` and `late activation`, different outcomes | 2 | met — Stage 2 explicitly keeps `hidden`/`hidden_on_planner`/`hidden_on_mfd` from excluding an own-side group, while `late_activation` still excludes |
| Enemy/neutral positions until fog-of-war: prose only | 2, 8 | met |
| QFE / airfield frequencies: leave out | 4 | met — absent from `BriefingFacts`' field list, consistent with "leave out" |
| Own radio presets: appended at end | 4, 7 | met |
| U1 (type-prior categories = body-layer's `op_class`, copied) | 3 | met |
| U2 (drawing scope: `Common` + own coalition, as recommended) | 6 | met, unchanged |
| U3 (`friendly_flights`: prose stays, structured data carried not rendered) | 4 | met — and verified against real parser behaviour: `world_enrich.enrich_mission` already enriches every group's route, not only ownship's (`enrich.py:98-104`), so the waypoint `location` field Stage 4 claims ("the already-enriched `world_ref`, same enrichment WP0 gets") is not a new dependency, it's reusing an existing one |
| U4 (bullseye via code, moved to Stage 4) | 4 | met — Stage 5 explicitly drops the field from `BriefingNarrative` |

### Findings

1. **Both design diagrams draw the legend answer flowing into the pilot's printed brief; Stage 6's own text says the opposite** — lens: Purpose / crew sense
   - Assumption: Diagram 1 has `LEGQ -. pilot's answer .-> BRIEF` (the legend-question output feeding `service.briefing_text`, the pilot's brief). Diagram 2 draws the same thing undotted: `QUEST --> RENDER`. This is not one diagram's slip — both design diagrams agree with each other and disagree with the prose.
   - In the sim: Stage 6's own text is unambiguous: legend answers are "forwarded into `RuntimeMissionUnderstanding` as a `territory_legend`... for Petrovich's data, **not rendered into the pilot's own brief** (the pilot already has the map in front of them; the question exists so Petrovich's own territory data has a legend, not so the pilot is told their own map back)." Stage 7's own implementation plan has no code path reading `territory_legend` at all, and the Stage 7 worked-example test (Rescue Angels, no drawings) wouldn't catch a Flaming-Aleppo-shaped regression either way.
   - The pilot would see, if the diagram were built instead of the text: a brief that repeats the pilot's own map back to him as a bullet list of colour-meaning pairs — the exact thing Stage 6's text says this choice avoids, and a deviation from the fixed template E1 commits to testing against.
   - Grounded in: the plan's own text (Stage 6), contradicted by the plan's own diagrams (Design Overview, both of them) — not my own reading of DCS.
   - Suggests: redraw both diagrams so `LEGQ`/`QUEST` only feeds `PDATA`/`OUT` (Petrovich's data), matching Stage 6's prose, before Implementer works from them. These diagrams are what the user reviewed per the diagram-review step (AGENTS.md); if they were approved as drawn, the user may have approved a flow the plan's own text never intended to build.

2. **`territory_legend` is a flat tuple of free-text answers, not territory** — lens: World truth / Unit of action
   - Assumption: Stage 6 collects distinct drawing colours and asks one free-text question per colour, forwarding the answers as `territory_legend: tuple[Tagged[str], ...]`. The plan's own diagram labels this "territory (legend answer)" and the "How far Petrovich's data travels" section treats it as finished, schema-complete data, same posture as `type_prior` ("ships now, consumed later").
   - In the sim: `mission.drawings` is confirmed not modeled anywhere in `miz/tree.py` (its docstring lists `drawings` among the fields left in the raw passthrough dict, never given its own dataclass) and this plan does not add one. So what travels to `MissionUnderstanding` is a bare list of player-typed sentences ("red is enemy-held", say) with nothing connecting a sentence back to a colour, a polygon, or a side — not the geometry, not even a colour key on the `Tagged[str]` itself per the plan's own type signature.
   - The pilot would see nothing wrong (this is Petrovich's data, not the printed brief). Petrovich, though, cannot do anything E7 asks of him with this: "hold friendly/enemy/neutral territory... as the pilot labelled them" needs a labelled *area*, and nothing here is an area. A future consumer reading `territory_legend` gets captions with no coordinates.
   - Grounded in: the plan's own module map (`miz/tree.py`'s docstring, confirmed by grep) and Stage 6's own field declaration — not my own assumption about what DCS drawings contain.
   - Suggests: either (a) state plainly that Stage 6 delivers the *interview*, not the territory, and defer the actual labelled-geometry object to a named future stage (the same way `type_prior`'s *consumption* is explicitly deferred, but here the *data itself* is incomplete, not just unconsumed) — or (b) carry the drawing's own geometry (already present in the raw `.miz`, per the research note's "prefer inspectable" convention this subproject already follows for other raw fields) alongside the colour so the legend answer attaches to a real shape.

### Questions for the user

1. Finding 2: should this pass ship `territory_legend` as caption-only data (explicitly deferring the labelled-geometry object to a later, named stage), or should Stage 6 be extended now to carry the drawing geometry so Petrovich's data genuinely holds territory this pass? Recommend: defer explicitly, named in Risks, rather than silently shipping half of E7.
2. Finding 1: should the two design diagrams be redrawn to match Stage 6's text before Implementer starts, given they were the artifact reviewed under the diagram-review step?
