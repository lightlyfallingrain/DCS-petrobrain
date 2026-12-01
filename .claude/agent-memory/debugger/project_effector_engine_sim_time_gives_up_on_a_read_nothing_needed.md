---
name: effector-engine-unneeded-read-gate
description: effector_engine.advance made EVERY row wait on read_args before evaluation, even a blind_write/no-condition row that never looks at the snapshot -- and the give-up clock for a stalled read is sim time, which freezes right alongside telemetry during the same connectivity gap, turning a momentary stall into an unbounded one
metadata:
  type: project
---

`body-layer/src/belief/effector_engine.py`'s `advance()` unconditionally tried
`client.read_args(...)` before even inspecting the row at `cursor.row_index` -- including for a
`WaitRow` (never needs a snapshot) and for a `SwitchRow` whose own effector is `blind_write` with
no `condition` (also never needs one: `_execute_switch_row` skips both the condition check and the
R12 self-check for exactly that case). Found 2026-11-30 debugging "SAU toggling needs a body-layer
restart after a DCS mission reset" (`plans/flight-lift-vector/debug-2026-11-30-sau-restart.md`).

**Why: the give-up clock is sim time, not wall time.** `EFFECTOR_CONDITION_READBACK_WAIT_S`'s
5-second give-up is `now_sim - cursor.read_first_attempt_sim`. If the same connectivity gap that
breaks `read_args` also stalls telemetry (`run_once` returns `[]`, so `runner.last_t_sim` never
advances), the give-up clock freezes too -- a row that needed no information in the first place
can stall indefinitely in *real* time, not just for 5 sim-seconds.

**How to apply**: whenever a per-row/per-step engine gates evaluation on a readback "just in
case," check whether every branch that would actually consume the readback already has its own
guard (here: `blind_write` bypasses the self-check, no `condition` means no condition-check) --
if so, the acquisition itself should be conditioned on the same guard, not run unconditionally
"to be safe." Also: a give-up/retry clock measured in sim time is only as live as whatever feeds
sim time -- if the SAME external failure can plausibly stall both the read-you're-retrying and the
clock-you're-retrying-against, the retry is not actually bounded in wall-clock terms.

See also [[mission-start-and-reset-patterns-bl-15]] (a different reset-completeness trap on the
same mission-restart surface, not this one).
