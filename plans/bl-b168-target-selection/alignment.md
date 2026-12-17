# BL-B168 — Target selection forms: alignment

Video game add-on context: Petrobrain is a hobby add-on for the DCS World flight-simulation video
game; targets are simulated mission units, nothing here touches real hardware.

## Goal check — 2026-12-17

Performed inline by the main loop under `/non-agentic-workflow` (the role file declares opus; this
session runs on Opus 5.5).

**Verdict:** CONCERNS

Inputs: `body-layer/ROADMAP/BL-B168.md` (the user's round-2 words, verbatim),
`docs/acceptance/2026-12-17-sortie-feedback.md`, `docs/concept/threat-levels.md`, the BL-B166
answers (Q4, never-guess), and today's behaviour read from code: `_handle_select_target` /
`_resolve_attack_target` (BL-14 Decision 14: scope by what/where, then **watched first, then the
closest unit**), `_handle_step` (left/right/near/far within the target's group), `[[BL-B102]]`
"target that", `belief.threat.envelope_for` and the group readout's *"Danger, {type}"* rule
(`speech.py`: the member with the widest believed engagement envelope leads).

### Why

Selecting a target is the step before the attack run: the 9K113 and the run guidance go to the
selected unit. The pilot has to do it at the moment he has least time (*"with target selection
commands, it costs time exactly when I don't have much time"*), so the command must be short and
land right first time.

Asked once more: what is "right"? Not the exact unit the pilot is looking at, which he cannot
name in two words, but **the right group, and inside it the unit most worth shooting first**.
The step commands correct the rest (*"Often it's more important to get a target selected in the
right group … By defaulting to most dangerous target in the group, by what player specified,
it's most probably the correct one."*).

### Player expectations

- **E1** — *"set target, 12 o'clock"* / *"set target, ahead"*: the **nearest group** in that
  direction is chosen, and inside it the **most dangerous unit** (user: *"pick the nearest one"*;
  read as the nearest group, see Q1).
- **E2** — *"set target, 12 o'clock, 2 km"*: the group that best fits that bearing **and range**
  is chosen, then its most dangerous unit (*"pick the one that matches best, highest threat unit"*).
- **E3** — a descriptor narrows the choice: *"set target, armor, …"* picks a group that holds
  armor and, inside it, the most dangerous **armor** unit (*"by what player specified"*).
- **E4** — *"set target, armor, north east of mark 3"*: groups lying in that compass direction
  **from the mark** are the candidates, not from ownship.
- **E5** — *"target that"* selects what Petrovich reported last (exists, `[[BL-B102]]`; must keep
  working).
- **E6** — the readback says what was picked (type, clock, range) so the pilot knows whether to
  step; `step left/right/near/far` then moves inside that group (exists, BL-14).
- **E7** — "most dangerous" is what Petrovich **believes**: a unit he has identified as able to
  shoot at the helicopter (widest believed engagement envelope) outranks one he has not. Never
  DCS truth. (derived, bounded-knowledge invariant)
- **E8 (derived)** — a unit the pilot has declared friendly or neutral (`[[BL-B12]]`) is never
  selected.
- **E9** — target selection stays fast and exact: never guessed (BL-B166 never-guess list); with
  nothing that fits, Petrovich says so ("no contact"), not "say again".

### Open assumptions

- **"Pick the nearest one" (E1).** Serves the why: nearest *group* in that direction, then its
  most dangerous unit. Would not: the nearest *unit*, which in a mixed group is usually a truck
  in front of the Shilka.
- **"Most dangerous" when nobody in the group is identified as a threat.** Serves the why: fall
  back to the nearest member (today's rule) — something is selected and step corrects it. Would
  not: refusing, or picking by a guessed class.
- **How well "2 km" must fit (E2).** Serves the why: the group nearest the spoken point (clock +
  range), the clock still bounding the direction. Would not: a hard ±tolerance that answers "no
  contact" for a group at 2.6 km when the pilot said 2.
- **"North east of mark 3" (E4).** Serves the why: candidates within that compass sector seen
  from the mark, the nearest to the mark first. Would not: anything NE of the mark at any range
  (a group 10 km past it).
- **Watched-first (today's tie-break).** Serves the why: keep it at the group level — a group the
  pilot asked to watch is the one he means. Would not: letting a watched *unit* outrank the
  group's most dangerous one.
- **Hostility.** Serves the why: enemy or unknown only (E8). Would not: any contact in scope.

### Findings

1. **Extending today's resolver the obvious way selects the wrong unit.** — lens: unit of action
   - Assumption: add a distance slot and a mark origin to `_resolve_attack_target`, keep its
     "watched first, then closest unit" winner.
   - In the sim: groups are mixed; the unit closest to the helicopter is often a truck or the
     group's lead APC, not the AAA or SAM.
   - The pilot would see: "Target, truck, 12 o'clock, 2 km", then has to step through the group,
     under fire, to reach the Shilka — the time the feature exists to save.
   - Grounded in: the user's words (*"defaulting to most dangerous target in the group"*).
   - Suggests: choose the group first, then the unit inside it by believed danger (E1–E3, E7).
     Architect decides how; the existing *"Danger, {type}"* ranking is the precedent.
2. **"triple A" is how the pilot says it; the descriptor table holds "aaa".** — lens: crew sense
   - The user's own example is *"set target, triple A, 1 o'clock, 3 km"*. Whisper will write
     "triple a" or "triple-A"; `DESCRIPTOR_WORDS` has `aaa` only. Without the spoken form, the
     descriptor drops out silently and the selection widens to any group at 1 o'clock.
   - Suggests: the spoken forms reach the descriptor table and the whisper prompt.
3. **A garbled part widens the selection instead of failing.** — lens: the non-obvious case
   - `_parse_select_slots` keeps whatever slots it found; a mis-heard descriptor leaves a
     where-only selection (the danger default covers that, and is arguably right); a mis-heard
     *where* leaves a what-only selection — the nearest armor anywhere. Asking is not guessing
     (BL-B166 Q4, *"probably"*). Q3.

Vignette walked: pilot in a turn, *"set target, 12 o'clock, 2 km"*. Two groups ahead: a convoy at
1.6 km (trucks, one believed armor) and a group at 2.3 km with a believed ZSU-23. Today: the
nearest unit, a truck at 1.6 km. Per E2 the 2.3 km group fits 2 km about as well as the 1.6 km
one; the range tie-break and the danger default both matter here (Q2). After the pick, *"Target,
ZSU-23-4, 12 o'clock, 2 kilometres"*; if wrong, *"step far"*.

### Questions for the user

1. *"set target, 12 o'clock"* — "pick the nearest one": the nearest **group**, then its most
   dangerous unit? (recommend yes; consistent with *"defaulting to most dangerous target in the
   group"*)
2. With a range given, two groups fit about equally (1.6 km and 2.3 km for "2 km"): prefer the
   closer fit, or the more dangerous group?
3. If part of a target command is mis-heard (the where), should Petrovich ask for it (*"say again
   where"*), or select from what he did hear?
4. *"north east of mark 3"*: how far from the mark should a group still count — within a few km,
   or anything in that direction?
5. When no unit in the chosen group is known to be dangerous, nearest member is the fallback —
   agree?

### User's answers, 2026-12-17 (verbatim)

> *"1 - yes*
> *2 - priorities as follows*
> *  - IFF: hostile, enemy, neutral, friendly*
> *  - More dangerous over less dangerous*
> *  - near over far*
>
> *3 - ask*
> *4 - up to 5 km (configurable)*
> *5 - yes"*

Read as (main loop): Q1 nearest **group**, then its most dangerous unit. Q2 candidates ranked
IFF first (hostile > enemy > neutral > friendly), then believed danger, then nearness. This
**revises E8**: friendly and neutral are ranked last, not excluded. Belief also holds *no verdict*
for most contacts (`belief.iff`: "unknown is never a value"), which the order does not place;
left to the plan as a user decision. Q3 a mis-heard part of a target command is asked for
("say again where"), not selected around. Q4 a group counts for "<compass> of mark N" up to 5 km
from the mark, tunable. Q5 nearest member when no unit in the group is a known threat.

**Later, 2026-12-17 (user, verbatim):** *"put unknown above neurtal"* — IFF order: hostile > enemy
> no verdict > neutral > friendly.

## Plan check — 2026-12-17

Self-review (main loop), against `plan.md` as written. **Verdict:** CONCERNS (one, for the user).

| expectation | stage | status |
|---|---|---|
| E1 | 2 | met — groups first, then the most dangerous unit; see finding 1 on "nearest" |
| E2 | 1, 2 | met — `range_km`, tolerance (U2), nearness measured to the spoken range |
| E3 | 1, 2 | met — descriptor filters groups and units; "triple A" spoken forms |
| E4 | 1, 2 | met — mark frame, compass ±45° from the mark, ≤ 5 km (tunable, Q4) |
| E5 | — | met — `target that` path untouched |
| E6 | — | met — readback and `step` untouched |
| E7 | 2 | met — danger = believed envelope only |
| E8 (revised by Q2) | 2 | met — friendly/neutral ranked last, not excluded |
| E9 | 3 | met — never held; "Say again where/type."; "no contact" unchanged |

### Findings

1. **Is the priority order the whole rule, or only a tie-break?** — lens: purpose
   - The plan applies IFF → danger → near to every selection. With *"set target, 12 o'clock"* and
     a truck convoy at 1 km (enemy) beside a no-verdict ZSU group at 4 km, IFF picks the convoy;
     with both no-verdict, danger picks the ZSU at 4 km — not "the nearest group" (Q1).
   - The user gave the order in answer to the range-tie question (Q2) and said "nearest" for Q1;
     both readings fit the words.
   - Suggests: ask. If the order is a tie-break only, nearness (to the spoken point) decides first
     and the order settles groups that fit about equally.

### Questions for the user

- Order everywhere, or nearest first with the order breaking near-ties? (Q6)

**Q6 answered 2026-12-17 (user, verbatim):** *"ask: "which one? group 1, trucks, near. group 2,
ZSU, mid distance." > "group <number>""* — when the nearest group and the most important one
disagree, Petrovich asks and the pilot picks by number. Built as `plan.md` Amendment 1; the
plan check's finding 1 is settled. Main-loop reading recorded there: a different IFF rank decides
outright, the question is for danger versus nearness within one IFF rank.
