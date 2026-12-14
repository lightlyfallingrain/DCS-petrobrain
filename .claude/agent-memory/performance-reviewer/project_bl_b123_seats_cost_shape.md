---
name: project_bl_b123_seats_cost_shape
description: BL-B123 (pilot/copilot seat gating) adds a second fresh current_crew_state() call per poll and threads a `station` string param through check_visibility/_callout_may_speak/attack_run alignment checks -- all negligible, approved with no mitigation
metadata:
  type: project
---

BL-B123 (Stages 1-6, pilot/copilot seat gating) touched several per-poll and per-candidate hot
paths. Reviewed 2026-12-12, verdict APPROVED, no mitigation needed:

- **Two `CrewConsole.current_crew_state()` calls per poll now**, not one: the pre-existing BL-16
  pre-poll read (`_crew_state_before_poll`, feeds `flying`/`seat` into `run_once`) plus a new
  *fresh* read at the `advance_effectors(role=...)` call site (Stage 5), deliberately not reusing
  the stale pre-poll value because the `SEAT_PILOT`/`SEAT_COPILOT` triggers fire off this same
  poll's just-updated `parked_flight_state` and the role lookup must agree with them. Each call
  builds one small frozen `CrewState` dataclass (plain attribute reads, no I/O) -- marginal against
  `effector_engine.advance`'s existing per-poll container rebuilds
  ([[project_effector_engine_replace_only_baseline_cost]]). `drain_attack_run`/`drain_where_is_it`/
  `_report_scope` add more calls but only when an attack run or query is active, not unconditionally.
- **`station: str` parameter threaded through `check_visibility` (per-candidate),
  `_callout_may_speak` (per-candidate, inside `ContactStore.tick`'s existing loop), and
  `attack_run._no_look_cause`/`_current_alignment` (once per poll, single target)** -- in every
  case it replaces a hardcoded `COCKPIT_MASKS[STATION_CO_PILOT]` literal with a dynamic key into the
  same 2-entry module-level `Final` dict (`cockpit_mask.py`), built once at import. Identical O(1)
  cost, no new allocation, no new per-candidate work -- `station` itself is computed once per poll
  (`NakedEyePerceptionSource.station`, set alongside `.optic`) not re-derived per candidate.

**Pattern worth watching, not acting on**: this project now has a documented case
([[feedback_poll_loop_fresh_vs_prepoll_state]], [[project_fresh_seat_read_vs_stale_poll_pattern]])
where two reads of the same per-poll state *must* differ in staleness on purpose. A third/fourth
per-poll `current_crew_state()` call site added later without the same "why this staleness"
justification would be the actual risk -- not the allocation cost, which stays negligible regardless
of count at this scale.
