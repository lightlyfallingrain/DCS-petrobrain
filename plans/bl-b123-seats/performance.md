### Performance Review

Batch: Stages 1-6 (BL-B123, pilot/copilot seats) · 8add838b..dff66252

### Findings

#### Extra `current_crew_state()` construction per poll
- **Location:** `body.py` `run_once`'s poll block now calls `crew_console.current_crew_state()`
  twice per poll where before this change there was one: once for the pre-poll `flying`/`seat`
  read (`_crew_state_before_poll`, line ~6455, pre-existing BL-16 call) and again, deliberately
  *fresh*, for `advance_effectors(role=...)` (line ~7256, new in Stage 5) so the role lookup agrees
  with the `SEAT_PILOT`/`SEAT_COPILOT` triggers that fire earlier in the same poll off this poll's
  own `parked_flight_state` update (documented reason: Notable Discovery 2 in `implementation.md`).
  `drain_attack_run`/`drain_where_is_it`/`_report_scope` each add one more call, but only when an
  attack run is active or a query/report command is being handled — not unconditional per poll.
- **Risk:** none at realistic scale. `current_crew_state()` builds one small frozen `CrewState`
  dataclass (8 fields, all plain attribute reads and one string comparison) — no DB touch, no
  iteration, no I/O. `effector_engine.advance` already rebuilds 4+ containers and a fresh
  `EffectorRunState` every poll regardless of activity (per prior PR finding,
  `project_effector_engine_replace_only_baseline_cost`), so one more small dataclass construction
  is marginal against that existing baseline, not a new cost class. The two-call pattern is also
  intentional, not an oversight: the two reads are deliberately different staleness (pre-poll vs.
  fresh), matching the project's own documented `flying`/`seat` lag convention
  (`feedback_poll_loop_fresh_vs_prepoll_state`, `project_fresh_seat_read_vs_stale_poll_pattern`).
- **Action:** MONITOR. If a future stage adds a third or fourth per-poll call site without the same
  "why this staleness" justification, that is worth a second look — not because the allocation
  itself is expensive, but because un-reasoned staleness differences between call sites are the
  actual risk this pattern carries (a role lookup disagreeing with a trigger that already fired is
  exactly the bug Stage 5 found and fixed during this same implementation).

#### `station` parameter threaded through per-candidate visibility and per-poll callout/alignment checks
- **Location:** `visibility.check_visibility` (per-candidate, called once per `WorldObjectCandidate`
  per poll), `contacts._callout_may_speak` (per-candidate, inside `ContactStore.tick`'s existing
  loop), `attack_run._no_look_cause`/`_current_alignment` (once per poll while a run is active,
  single target — not per-candidate).
- **Risk:** none. In every case `station` is a plain string parameter resolving
  `COCKPIT_MASKS[station]` — a 2-entry, module-level `Final` dict built once at import time
  (`cockpit_mask.py`). This replaces a previously hardcoded `COCKPIT_MASKS[STATION_CO_PILOT]`
  literal with a dynamic key of the same dict; the lookup cost is identical (O(1), no allocation).
  No new per-candidate work was added — the candidate loops themselves are unchanged, and `station`
  itself is computed once per poll (`body.py`'s `_apply_active_gaze` sets
  `NakedEyePerceptionSource.station` alongside `.optic`, mirroring the existing per-poll-mutated
  field pattern) rather than re-derived per candidate.
- **Action:** NOW — no mitigation needed; this is already the cheap shape.

#### Five new seat gates on voice-command handlers
- **Location:** `crew_console._handle_observ_on`/`_handle_observ_off`/`_handle_point`/
  `_handle_launch`/`_handle_engage`'s `weapon == "missiles"` branch — one
  `self.current_crew_state().seat != "copilot"` check added as the first line of each.
- **Risk:** none. These run only when the matching voice command is actually dispatched (not every
  poll), and each adds one more `CrewState` construction identical in cost to the ones already
  discussed above.
- **Action:** NOW — no mitigation needed.

#### No full-dataset iteration, no blocking I/O, no new allocation inside existing per-candidate loops
Checked directly: `ContactStore.tick`'s contact loop and `check_visibility`'s six-gate chain are
structurally unchanged (same cheap-before-expensive gate ordering, same loop bounds) — the seat/
station work adds parameters and dict lookups to code already executing on that path, not a new
pass over the dataset. `advance_effectors`'s per-poll cost shape (rebuilds containers regardless of
activity) is pre-existing and already reviewed (`project_effector_engine_replace_only_baseline_cost`);
this change adds one more cheap `role` string argument, not a new container.

### Verdict
APPROVED
