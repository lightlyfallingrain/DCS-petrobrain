---
name: replace-can-silently-inherit-a-stale-flag
description: dataclasses.replace(previous, ...) carries forward any field you don't name -- a "reset" transition that adds a new discriminator field (e.g. BriefingState.adopted) must explicitly override it in every return branch, or a stale True leaks across a genuine reset
metadata:
  type: feedback
---

When a state-machine function builds every new state via `dataclasses.replace(previous, ...)`
(the `BriefingState`/`advance_briefing_state` construction-site discipline, `belief/briefing.py`),
adding a new field whose value should depend on *this call's own arguments*, not on whatever the
previous state happened to carry, is a trap: `replace()` keeps every field you don't name.

**Concretely (BL-15 Stage 2 review fix #1, `plans/bl15-mission-start/review-stage2-stages5-6.md`):**
adding `BriefingState.adopted: bool` and setting it only in the success branch of `_advance_on_
reset` would have let a genuine mission restart's `replace(previous, phase="failed", ...)` branch
(the `event_key is None` case) silently inherit `previous.adopted` — so one mission's adopted-first-
event status could leak into the *next* mission's state if that next mission's key came back null.

**How to apply:** when a reset/transition function adds a new per-transition field, grep every
`replace(previous, ...)` (or equivalent) call site inside that function and confirm each one either
(a) sets the new field explicitly from this call's own inputs, or (b) is provably unreachable by
the field's own concern. Add a unit test that poisons `previous` with the field set to the
*opposite* of what this call's arguments would produce, and asserts the new state does not carry
the poisoned value forward — this is the counterfactual that actually exercises the
`replace`-inheritance hazard, not just "does the happy path set the field correctly."

See also [[feedback_sane_values_always]] (root CLAUDE.md's "sane values, always" rule) — a leaked
discriminator field is the same class of defect as a leaked stale value, just structural rather
than numeric.
