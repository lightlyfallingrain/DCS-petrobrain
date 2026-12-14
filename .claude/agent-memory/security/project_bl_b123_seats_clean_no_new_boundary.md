---
name: project_bl_b123_seats_clean_no_new_boundary
description: BL-B123 (pilot/copilot seats) deep analysis -- approved clean; seat/role/station params all derive from the already-allow-listed apw_seat field, no new trust boundary introduced
metadata:
  type: project
---

Deep analysis (Mode 2) of `feature/bl-b123-seats` Stages 1-6 (`8add838b..dff66252`), body-layer
only. Full writeup: `plans/bl-b123-seats/security.md`.

**No new externally-sourced input.** This feature threads `CrewState.seat` (and the derived
`station`/`role` parameters it feeds into `check_visibility`, `_sequence_for`/`advance`,
`_no_look_cause`/`_current_alignment`/`decide`/`query`, `_callout_may_speak`) through a large
number of call sites, but every one of those values ultimately comes from `belief.ai_pilot_wheel.
_as_seat`'s closed string-equality allow-list (`"pilot"`/`"operator"`/else `None`) -- re-verified
unchanged on this branch, same as `[[project_seat_change_triggers_deep_analysis]]` found on
`feature/seat-change-triggers`. A feature that widens *internal* consumption of an
already-validated field, with no new external entry point, needs no new boundary check -- the
work here was confirming that claim by reading every new keyword's call chain back to its source,
not re-validating `apw_seat` itself.

**Pattern worth repeating**: when a plan's own "Affected Files" list is a long thread-a-parameter-
through-many-functions change (seat → station/role on five-plus modules), the fast security check
is "does any new parameter's value set include anything beyond what the one validated source can
produce" -- here the answer was no (`Literal["pilot","operator"]|None` → `Literal["pilot",
"copilot"]`, a closed two-way derivation, never an unvalidated string reaching a dict lookup or a
conversion).
