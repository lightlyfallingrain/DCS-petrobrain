# BL-B168 — Target selection forms the pilot actually says: plan

Video game add-on context: Petrobrain is a hobby add-on for the DCS World flight-simulation video
game; targets are simulated mission units, nothing here touches real hardware.

Inputs: `plans/bl-b168-target-selection/alignment.md` (goal check E1–E9, the user's answers
Q1–Q5 and "put unknown above neutral"), `body-layer/ROADMAP/BL-B168.md`. Architect pass performed
inline by the main loop under `/non-agentic-workflow` (2026-12-17).

### Goal

*"set target, <what>, <where>"* chooses the right **group** — by the pilot's priority order —
then the **most dangerous** unit inside it, with a spoken range ("2 km") and a direction from a
mark ("north east of mark 3") as new forms of *where*; a mis-heard part is asked for.

### What exists, and what this plan reuses (step 3a)

| Concern | Existing | Reused how |
|---|---|---|
| Parsing | `command_matcher._parse_select_slots` → descriptor/clock/sector/relative/band/referent; `vocabulary.parse_range_km` (1–20 km before a unit word) | two slots added: `range_km`, `mark` (+ which frame a sector is in) |
| Candidate scoping | `CrewConsole._report_scope` (what/where filter over live contact facts) | unchanged for the ownship frame; a mark-frame filter beside it |
| Selection + task | `_handle_select_target` → `attack_target_task`, group-mates `watch`, deferred readback `render_target_readback` ("Target, armour, 2 o'clock.") | unchanged; only the winner rule (`_resolve_attack_target`) is replaced |
| Danger | `belief.threat.envelope_for(classification)` — the group readout's *"Danger, {type}"* rule (widest believed envelope leads) | same measure, per unit |
| IFF | `facts["iff"]` (`verdict` friendly/enemy/neutral, `hostile` flag; absent = no verdict), BL-B12 | ranks candidates |
| Groups | `store.group_for_contact` (perceived groups) | the unit of choice |
| Mark positions | `MissionMemory` in `body.py`, reached by closures (`_mark_ops_fn`) | one injected lookup `CrewConsole.mark_position` |
| Step | `_handle_step` (left/right/near/far within the target's group) | unchanged |

**Constants grep:** `CLOSE_RANGE_M`/`FAR_RANGE_M` (report bands) and `CALLOUT_GROUP_CLOCK_SPAN_HOURS`
(clock tolerance) govern *where* today and stay. No constant governs a mark radius or a spoken-
range tolerance: new tunables `TARGET_MARK_RADIUS_M` (5000, user Q4) and
`TARGET_RANGE_TOLERANCE_FRAC` (first cut, U2).

### Affected Modules / Files

- `audio-adapter/src/vocabulary.py` — descriptor spoken forms ("triple a", "anti aircraft" →
  `aaa`) and their prompt words; `parse_mark_origin` ("<compass> of|from mark N").
- `audio-adapter/src/command_matcher.py` — `_parse_select_slots`: `range_km`, `mark`, and
  `unheard` ("where" | "what") when words were left that no slot took.
- `body-layer/src/belief/target_choice.py` (new, pure) — the ranking: IFF rank, danger, nearness;
  group first, then unit. State params over facts, no console state.
- `body-layer/src/belief/crew_console.py` — `_resolve_attack_target` delegates to it; the mark
  frame; `unheard` → "Say again where/type."; `mark_position` lookup attribute.
- `body-layer/src/body.py` — sets `crew_console.mark_position` from `MissionMemory`.
- `body-layer/src/belief/speech.py` — no change (readback stays type + clock).
- Tests in both subprojects; `defaults.toml` regenerated.

### Design Overview

```mermaid
flowchart TD
  S["set target, what, where"] --> P{parsed?}
  P -->|words left over, no where| W["Say again where."]
  P -->|words left over, where heard, no type| T["Say again type."]
  P -->|ok| C[candidate units: what + where]
  C -->|where = clock/sector/relative/band| O[ownship frame: _report_scope]
  C -->|where = compass of mark N| M["mark frame: in that compass sector from the mark, within 5 km"]
  C -->|range N km| R["keep units within the tolerance of N km"]
  O --> G[group the candidates]
  M --> G
  R --> G
  G --> RG["rank groups: IFF, then danger, then near"]
  RG --> RU["inside the winner: rank units (of the named type) the same way"]
  RU --> SEL[select + readback: Target, ZSU-23-4, 12 o'clock.]
```

**Ranking key (one function, used for groups and for units):**

1. **IFF** — hostile < enemy < *no verdict* < neutral < friendly (user Q2 + "put unknown above
   neutral"). A group's IFF is its best-ranked member's.
2. **Danger** — the widest believed engagement envelope (`envelope_for(...).range_max_m`), larger
   first; no envelope = least dangerous. A group's danger is its most dangerous member's.
3. **Near** — distance to the *reference*, smaller first: the spoken range when one was given
   (|range − N km|), else the mark when the mark frame is used, else ownship. A group's nearness
   is its nearest candidate member's. (Q1 "nearest group"; Q5 fallback falls out: with nobody
   dangerous, nearest wins.)

Watched-first (BL-14 Decision 14's tie-break) is **dropped**: the user's order replaces it (U1).

### Implementation Plan

**Stage 1 — parsing (audio-adapter).**
1. Descriptor spoken forms: "triple a", "triple-a" (→ normalised), "anti aircraft" → `aaa`;
   words added to the prompt tables (Reviewer's vocabulary/prompt check).
2. `parse_mark_origin(text)` → `(sector, mark_index)` for "<compass> of|from mark <N>", N via
   the digit resolver (BL-B166). When present, the compass word is the mark frame's, and the
   plain `sector` slot is not set.
3. `range_km` from `parse_range_km` (existing, 1–20 km, sound-alike digits).
4. `unheard`: after slot parsing, words left that are not the verb/"target", glue ("of", "from",
   "mark", unit words, filler) or a recognised slot word → `"where"` when no where-slot was
   parsed, else `"what"` when no descriptor was parsed; otherwise unset. Tests: the user's four
   forms, whisper variants, leftover detection both ways, no false `unheard` on clean commands.

**Stage 2 — choosing (body-layer).**
1. `belief/target_choice.py`: `rank_key(facts, contact, reference)` and
   `choose(candidates, groups, reference) -> contact_id | None` — group first, then unit. Pure.
2. `_resolve_attack_target`: build candidates (ownship frame via `_report_scope`, or mark frame:
   `mark_position(N)` → facts' world position within `TARGET_MARK_RADIUS_M` and the compass
   ±45° wedge seen from the mark; unknown mark → "Unable, no mark N."), apply the range
   tolerance, then `choose`. The descriptor still filters both stages (E3).
3. `body.py`: `crew_console.mark_position = lambda n: ...` over `MissionMemory` (read live).
4. Tests: E1–E4 vignettes (truck nearer than the Shilka → Shilka; two groups at 1.6/2.3 km for
   "2 km"; hostile beats enemy beats no-verdict beats neutral beats friendly; mark frame inside
   and outside 5 km; descriptor inside a mixed group); E5/E6 unchanged (`target that`, `step`).

**Stage 3 — asking (body-layer).**
`unheard` → *"Say again where."* / *"Say again type."* (Q3; asking is not guessing — BL-B166
Q4). No hold: target selection stays a short, never-guess command, so the pilot repeats the whole
command (BL-B166 Q5 precedent). Test both, and that a clean command never asks.

**Stage 4 — flight card** (`#needs-flight`, `main` after merge).

### Risks & Unknowns

- **Whisper's form of "triple A"** is unmeasured; Stage 1 covers the likely spellings, the speech
  log shows the rest.
- **IFF coverage**: most contacts carry no verdict; then danger and nearness decide — intended.
- **Leftover-word detection** could ask on harmless extra words ("set target please, …"); filler
  is excluded, and the test set includes the user's own phrasing.
- **Danger is class-level for a classified-but-untyped unit** (`threat.py` rollup: worst case of
  the class) — a "SAM" outranks an "AAA" even when the SAM is a short-range one. Believed, not
  true; acceptable.

**Second-order effect:** the ranking module is the natural home for the "highest threat" default
the `engage`/9K113 path and future group callouts may want; it narrows nothing else.

### Amendment 1 (2026-12-17) — ask when nearest and most important disagree

**User, verbatim:** *"Q6 - ask: "which one? group 1, trucks, near. group 2, ZSU, mid distance." >
"group <number>" / U1 - yes, drop / U2 - yes / U3 - yes. More likely case is class, not type."*

1. **When Petrovich asks.** After ranking (IFF → danger → near): if the top group is not also the
   **nearest** group *within the same IFF rank*, he asks instead of choosing. A different IFF rank
   is not a conflict (an enemy group beats a no-verdict one outright); the question is danger
   versus nearness, as in the user's example. Otherwise he selects as before.
2. **The question.** *"Which one? Group 1, ZSU-23-4, mid distance. Group 2, trucks, near."* —
   each group named by the unit that would be selected in it (its most dangerous) and a distance
   word from the report bands (near / mid distance / far, `CLOSE_RANGE_M` / `FAR_RANGE_M`; "mid
   distance" is the user's word). **REVISED (user, verbatim): *"`Always just those two groups,
   numbered by distance.` - no. Depends on situation. However, limit to three options. Most
   dangerous first."*** — the options are the groups of the top IFF rank in ranking order
   (danger, then near), **at most three**, numbered in that order (most dangerous = 1); the
   nearest group is always among them (it replaces the third when it would fall outside).
3. **The answer.** *"group <number>"* — a new voice command, valid only while a choice is open;
   selects that group's unit exactly as a direct selection would (task, readback, group-mates
   watched). Window: as BL-B166's hold — from when the question is heard (`busy_until_sim` +
   `REPAIR_HEARD_BUFFER_S` + `REPAIR_HOLD_S`, reused, not new constants). "say again" repeats the
   question and restarts the window; another command or "disregard" drops it; expiry is silent.
   A "group N" with no choice open → "Say again?"; N not offered → "Say again?" and the choice
   stays open.
4. **U3 wording** — *"Say again class."* (user: the mis-heard word is more likely a class —
   armor, AAA, SAM — than a type).

Stage 3 grows by items 1–3 (body-layer `_pending_target_choice`, adapter token `choose_group`
with a number slot read by the digit resolver).

### Co-moving Fields (Amendment 1)

| Field | Written by | Transition | Must hold true after |
|---|---|---|---|
| `_pending_target_choice` | internal | select resolves to a conflict | set: two `(contact_id, label)` options, `expires_sim` from the heard question |
| `_pending_target_choice` | external | "group N" (N offered) | `None`; `attack_target` task for that option's unit |
| `_pending_target_choice` | external | "say again" | unchanged options; `expires_sim` recomputed |
| `_pending_target_choice` | external | other command / addressed / disregard | `None`, the transcript handled normally |
| `_pending_target_choice` | internal | expiry (lazy) | `None`, silent |
| `_pending_repair` | — | choice opened | untouched (independent; a select is never held) |

### Decisions Requiring User Input

**Answered 2026-12-17 (user, verbatim):** *"U1 - yes, drop / U2 - yes / U3 - yes. More likely
case is class, not type."* — all three as recommended; U3's wording is "Say again class."

- **U1: Drop "watched first" from target selection** — the user's order (IFF, danger, near)
  replaces BL-14's "watched beats unwatched, then closest". — recommend: drop; why: the order you
  gave is complete, and a watched truck should not beat the group's Shilka.
- **U2: How far off a spoken range may a group be** — "2 km" accepts groups within ±50 % (1–3 km),
  tunable. — recommend: ±50 %; why: a pilot's range call is a quick estimate; too tight answers
  "no contact" for a group at 2.6 km.
- **U3: "Say again type." when the type was mis-heard but the where was heard** — recommend: yes;
  why: your round-2 example asks for the target type, and the danger default would otherwise
  silently pick a different kind.
