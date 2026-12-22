# BR-2 — Brain uses the Lua rules, then answers in free text

DCS World video game add-on: Petrovich is a simulated crew member; nothing here controls real hardware.
Workflow: `/non-agentic-workflow` (user, 2026-12-22); all verdicts are self-review.
Accepted intent: `explore-notes.md`, expectations: `alignment.md`, entry: `brain-layer/ROADMAP/BR-2.md`.

## Goal

"Petrovich, …" reaches the brain. The brain answers a cross-source question in one short spoken answer, or
carries out a command **through the same Lua rule the pilot's voice runs**. Every fact spoken comes from a
tool result, and every position is rendered by code at speech time.

## Scope

- Stage 1: brain commands are Lua rules (rule id + typed parameters). Basic-function fixes (E18).
- Stage 2: free-text answers (`say`) with code-rendered refs; new query tools (route, threats, briefed areas, between).
- Stage 3: complex commands built from Stage 1 + 2 (route-leg scan). No new action.

**Not in scope:** weapons, sight, flight, handover through the brain (U2, A8). Brain initiative (A10).
BL-B174 matching logic stays separate. Old Stage 4 (landmark on `report`) and Stage 6
(`remember_location`): dropped. The mark rules cover remembering a place, and `[[BL-B79]]` stays
closed by construction. Old Stage 7 tuning: flight feedback, in batches.

## Design

```mermaid
flowchart LR
  P["'Petrovich, …'"] --> AA[audio-adapter: addressed] --> B[body: escalate]
  B -- "question + header + tool specs + rule catalogue" --> L[brain-layer tool loop]
  L -- "query tool" --> B
  L -- "native command → validated rule + params" --> V{body validates}
  V -- ok --> HC["handle_command(rule, slots) = same Lua rule as voice"]
  V -- bad --> U["Unable, …"]
  L -- "FINAL say 'text with [refs]'" --> S{body validates}
  S -- ok --> R[render refs at speech time: clock, km, provenance, IFF]
  S -- bad --> T[template answer or Unable]
```

### Stage 1 — commands are Lua rules

- **D1 Native Ollama commands (U5).** Offer one command tool per eligible Lua rule alongside query tools.
  A single command call ends the turn. Map its name and typed arguments to the existing body command
  reply. Reject multiple calls without executing any. Body dispatches through voice's
  `handle_command(rule_id, slots)` (E3).
- **D2 Catalogue derived from the loaded rule set**, sent in the escalation payload in place of the hand
  list `BRAIN_COMMANDS`/`BRAIN_COMMAND_SPECS` (removed). Per rule: id, params, and one example (its first
  pattern, as a hint only). A rule added or reworded in Lua reaches the brain without code changes.
- **D3 Eligibility.** A rule is offered only if it is category `always` and not in
  `BRAIN_FIXED_ONLY_RULE_IDS`: `engage`, `disengage`, `weapons_armed`, `weapons_safe`, `observ_on`,
  `observ_off`, `point`, `launch`, `fence_in`, `fence_out` (U2 + `launch`; fence calls are the pilot's own
  and will carry weapons readiness). Flight and handover categories are excluded by category. A test fails
  when an id in the list is missing from the shipped rules. Asking for an excluded action gives
  "Unable, fixed command only."
- **D4 Parameter schema is body-owned and keyed by slot field.** The fields are the ones the Lua handlers
  read (`s.clock`, `s.relative`, `s.index`, …). Each field has a value type taken from body's own action
  enums and bounds: forward clock hour, compass word, `left|right|ahead`, band word, integer index, metres,
  degrees 0–359, short descriptor text. A rule's params come from its patterns' declared slot types, with
  filter types expanded to their fields. `referent` is never a model param: a `target` ref plants a
  `[[BL-B102]]` mention and sets it. A slot type without a schema means the rule is not offered, and the
  load is logged loudly. A test covers every slot type in the shipped rules.
- **D5 Validation on both sides.** brain-layer checks a command final against the catalogue it was sent.
  An error goes back to the model as an observation (one retry, inside `BRAIN_MAX_TOOL_ROUNDS`). Body
  re-validates against the rule set in force: id eligible, params known and in range, target offered.
  Anything else degrades to "Unable, no answer." The Lua handler's own checks (for example the waypoint
  range) still apply.
- **D6 Crew words to the model and the pilot.** Tool summaries use callout words (classification label,
  integer clock, whole or half km, "seen earlier"), with no `OP_*` codes and no seconds. "Which one" names
  each option by position and type (explore 2026-11-16, answer 2).
- **D7 Shared Qwen residency (U6–U7).** One configurable context length (default 8,192 tokens) and
  keep-alive for native chat, speech picks and warm-up. Mission Interpreter (MI) needs Inkling at mission
  start, so warm Qwen only after **both** take-off and MI briefing work, whichever comes second. No startup
  preload. Warm once with a representative native-tool prompt; discard its reply, dispatch nothing.

### Stage 2 — free-text answers

- **D8 `FINAL say "<words with [REF] markers>"`.** The model writes the order and the glue. Body rejects
  digits, clock, range, bearing and side words in the text, and any ref not offered this turn, and caps the
  length (Q6: at most 4 items). Each `[REF]` is rendered at speech time:
  - contact: `<type>[, <IFF word>], <clock> o'clock, <km>[, seen earlier]`
  - briefed area: `<kind> area, <clock> o'clock, <km>, briefed, not seen`
  - waypoint: `waypoint <n>, heading <deg>, <km>`
  - place: name + clock + km
- **D9 Category lists are code-owned.** A list tool (threats, between) returns its items in code order and
  marks the result `complete`. If a `say` omits any of the first 4 items (or the "and N more" count), it
  degrades to the template rendering of that list (Finding 6: omission).
- **D10 Danger order by code** (Q7): the threat-levels table (`docs/concept/threat-levels.md`), by type and
  range. Seen-earlier contacts stay in the list (Finding 5).
- **D11 Comprehensive read-only query set** (user, 2026-12-22: *"For stage 2 and 3 a comprehensive query tool
  set from body/belief is important. Brain layer must independently query for information that it needs to
  answer/action."*). Stage 2 opens with an inventory of what body knows: belief contacts, IFF, mission memory,
  marks, route and waypoints, briefing and area picture, own state, tasks, and world places and terrain.
  Every item the pilot could ask about gets a `BrainTool` (`BrainTool.invoke`, body-bound context), and the brain
  chooses what to query. Minimum: `get_route`, `get_threats` (seen now, seen earlier, known enemy areas),
  `get_briefed_areas`, `get_between(target)`; target is a named place, mark or waypoint, else the selected
  target, else ask (Q4). Briefed = brief page area picture only (BL-B12); the threat line has no position.
  Contact summaries carry the IFF verdict when held. Bounded perception holds: tools answer only from
  Petrovich's knowledge.
- **D12 Interruption** (Q5): the `say` answer is a deferred positional reply. If an urgent callout cuts in,
  the unspoken remainder is spoken when the channel is free, re-rendered then (E16).

### Stage 3 — complex commands

- **D13 Route-leg scan** ("scan along the route to waypoint 3"): the model reads the waypoint's clock or
  bearing from `get_route` and fires `scan_clock_*` or `scan_bearing_deg`. Contacts are reported as found,
  the same as a phrasebook scan (Q9). No new action.

## Affected modules

- body-layer:
  - `belief/tool_api.py` (catalogue, schema, new tools)
  - `belief/brain_reply.py` (command/say validation)
  - `belief/escalation.py` (payload)
  - `belief/crew_console.py` (`_handle_brain_command`, say rendering)
  - `belief/speech.py`, `belief/tools.py` (crew-word summaries, disambiguation)
  - `rules/loader.py` (expose rule slot types)
  - `tuning.py` and generated defaults (if a new tunable)
- brain-layer — native schemas, decider, reply parsing, Ollama client, template picker and startup.
- body-layer — take-off and MI completion coordination.
- world-model: corridor query only if no existing endpoint serves it (checked at Stage 2 start).

## Verification

- Each subproject's fast tests while working. Full suites in their venvs at each stage end.
- Differential test: a brain-carried `{rule, params}` produces the same lines, tasks and markers as the
  voice slots for the same rule (E3).
- Brain bench on local Ollama: the pilot's four examples plus E18 basics (`report left`, `scan waypoint 3`,
  `follow it`, refusals); pass rate and latency.
- Both event orders and duplicate notifications tested. After the warm-up, alternate commands and picks:
  residency, latency, timeouts, correctness.
- Flight card only if agreed; flight feedback in batches.

## Risks

- The small model fills params wrongly → mitigated by the D5 retry and validation. Measured in the bench.
- Schema drift between adapter parsers and body fields → the D4 load check and test catch an unknown type.
  Values are bounded by body.
- Prompt growth slows rounds → D7. Measured.

## Decisions Requiring User Input

**Answered 2026-12-22 (user):** *"5 - finish when speech is free / 8 - "seen earlier" / others as
recommended"*; D1's id + params contract; design approved (*"yes"*, with D11's comprehensive query set). Earlier U1–U4 (2026-11-01) stand. U1 is revised for voice
garbles by BL-B174.

- **U5 Answered 2026-12-22.** Use native command tools with D5 validation.
- **U6 Answered 2026-12-22.** Share Qwen context and residency across speech and brain (D7).
- **U7 Answered 2026-12-22.** Gate representative warm-up on take-off and MI completion (D7).
- **U8 Open.** Air start: no take-off edge, so no warm-up (*"For air-start missions, no special rules"*).
  Probes fly air starts, so the first turn loads cold (~9 s, past timeouts). Recommended: warm once MI is done.
