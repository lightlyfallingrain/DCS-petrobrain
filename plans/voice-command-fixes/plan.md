# Voice and command fixes (plan)

DCS World video game add-on; Petrovich is a simulated crew member, nothing touches real hardware.

Non-agentic workflow (user direction 2026-12-23): self-review, no independent agents. Branch `feature/voice-command-fixes` from `experiment/codex` `75b8e861`.

## Scope

| Item | Change |
|---|---|
| BL-B29 | `cancel_task` also hears "cancel all" and "cancel everything" (`config/rules/tasks.lua`) |
| BL-B167 | "set mark bearing 000 [distance] 2 km": new `set_mark_bearing` rule + `mark.from_here(bearing_deg, distance_m)` action |
| BL-B170 | Immediate `look <where>` with OBSERV on but gyros not aligned queues the look and says "Stand by."; it starts on alignment |
| AC-B14 | `handle_ai_pilot_goal_command` rejects out-of-vocabulary/out-of-range fields, as `handle_sight_target_command` does |
| BL-B162 | Remove the one law's stage switches and their off forms |

Non-scope: matcher slips (AA-B9), "heard in full" (BL-B158), the full BL-B134 readback rework.

## Design

- **BL-B167.** Origin = ownship at PTT release (`ownship_at_or_before(ownship_history, ptt_release_wall)`), live ownship as fallback — the same sample `mark.here()` uses; factored into one helper. Offset through the existing `_mark_offset_from`. Two patterns (with and without the literal "distance"), as `set_mark_from`. `MarkActionOps.from_here` is optional (`None` → `NOT_READY`), like `add`/`get`/`count`. Readback "mark N." / `unable("OFF_MAP")`.
- **BL-B170.** `_handle_point`: `sight_phase_is_sighting and not sight_aligned` → `pending_point_request = PendingPointRequest(slots, now_sim)`, answer `render_stand_by()`. `drain_pending_point_request` already waits for `sight_aligned` and times out with "unable, guidance not ready". "Stand by" applies the user's BL-B134 rule (accepted, not yet acting). Existing tests meaning "OBSERV on and usable" set `sight_aligned = True`. The racy `test_body.py` poll-loop test named in the entry is already fixed (stops from inside the poll).
- **AC-B14.** Lua rejects (debug log, return) when `param`, `altitude_target_ref`, `hvrt_direction`, `hvrt_step` is present and outside its vocabulary, or a present numeric target is non-finite or outside `api/server.py`'s bounds. Bounds are Lua constants held equal to the Python ones by a parity test. `send_ai_pilot_goal`'s docstring becomes true.
- **BL-B162.** Switches `ground_ahead`, `ground_perf`, `slip_pedals`, `speed_lift`, `climb_by_speed`, `slip_rest_blend` (U117 list; `break_spare` not in it). Remove `*_on` predicates, off branches, profile keys, debug-API ranges, and tests of off forms. Gate: toy digest of the on-form control writes bit for bit against base `75b8e861`.

## Verification

- Fast tests while building; full body-layer, aircraft-layer, audio-adapter suites at the end.
- `tools/check_rules.py` (rules load, collisions) and regenerated `audio-adapter/tests/fixtures/shipped_rules.json`.
- BL-B162 digest: `stage5_digest.lua`-style run, base vs branch, every step equal.
- Command map redrawn after merge (vocabulary changed).
