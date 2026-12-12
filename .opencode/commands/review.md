---
description: Review an implementation against its plan since a base commit; read-only verdict
agent: reviewer
---

Petrobrain is a hobby add-on for the DCS World flight-simulation video game;
this is simulated game code, not real hardware.

Review the implementation against the approved plan below, following your
agent instructions exactly (read plan, diff against the named base, check
invariants/tests/tuning, rerun fast checks if your permissions allow,
report verdict). Do not edit anything.

Arguments: $ARGUMENTS
Expected form: `<plan-path> <base-ref>`
Example: `plans/body-layer/plan.md origin/main`

If the plan path or base ref is missing or does not resolve
(`git rev-parse <base-ref>` fails), report `BLOCKED` saying what you need.
Do not guess a base.
