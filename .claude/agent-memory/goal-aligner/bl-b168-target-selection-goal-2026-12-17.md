---
name: bl-b168-target-selection-goal-2026-12-17
description: BL-B168 target selection goal check (CONCERNS) — group first, then the believed most dangerous unit; today's resolver picks the nearest unit; Q1-Q5 answered 2026-12-17
metadata:
  type: project
---

BL-B168 goal check, 2026-12-17 (`plans/bl-b168-target-selection/alignment.md`, E1–E9, CONCERNS).

Why: target selection precedes the attack run and happens when the pilot has least time; "right"
means the right **group** and, inside it, the unit most worth shooting first -- step corrects the
rest (*"By defaulting to most dangerous target in the group, by what player specified, it's most
probably the correct one."*).

Filling that breaks it: keep `_resolve_attack_target`'s "watched first, then closest **unit**"
and just add distance/mark slots -- in a mixed group the nearest unit is a truck, not the Shilka.
"Most dangerous" exists already as the group readout's widest-believed-envelope rule.

Spoken-form gap: the user says "triple A", the descriptor table holds "aaa".

**Answered 2026-12-17:** Q1 nearest group, then most dangerous unit; Q2 rank candidates by IFF
(hostile > enemy > neutral > friendly), then believed danger, then near over far -- friendly is
ranked last, not excluded (my derived "never friendly" was wrong); Q3 ask for a mis-heard where;
Q4 up to 5 km from a mark, configurable; Q5 nearest member when no known threat.

**How to apply:** when a selection command names a place, ask which *unit of action* it resolves
to -- group vs unit -- before extending an existing resolver. Related:
[[bl-b166-command-repair-goal-2026-12-17]].
