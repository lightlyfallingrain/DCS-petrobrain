### Debug Report

### Observed Issue

User, sortie 7 (2026-11-30): *"SAU - seems to work on first flight. If mission resets, need to
restart body layer for SAU toggling to work."* Log evidence
(`/Users/sg/Code/DCS-petrobrain-epochfix/docs/acceptance/logs-2026-11-30/s7-aircraft_layer_debug.log`):

- 10:36:20 `flight take seq=14` (fd_mode off->m1 acked by Lua immediately) -- **zero** `device=10`
  cockpit-switch commands followed for the SAU H/K/T-off handover.
- 10:36:35 `flight cmd kind=release seq=15` -- `device=10 cmd=3005` press+release (H-on), then
  `cmd=3001` **press with no release** (K-on) -- the hand-back sequence stalled mid-channel, 17
  real seconds with no further write, until the user restarted body-layer at 10:36:54 (a new
  `command_reset_epoch`, confirmed from Lua echoing `(was <old-epoch>)`, not `(was nil)` -- a
  body-layer process restart, not a second DCS/mission restart).
- After the restart, every take/hand-back in the same session (and the next, `s8`) wrote every
  channel, pressed and released, immediately.

Coordinator-supplied counter-evidence (`s8-aircraft_layer_debug.log`): the *next* DCS-session
restart, on the *same* (already-once-restarted) body-layer process, worked correctly on its very
first take. "Previous mission ended while Petrovich held the controls" was checked and does
**not** distinguish the two cases -- `s6` (before the broken `s7`) and `s7` itself (before the
working `s8`) both end mid-flight with `fd_mode == "m1"`, logged with no release.

### Hypothesis

**Every row evaluated by `belief.effector_engine.advance` was made to wait on a successful
`client.read_args(...)` snapshot before it could run, even a `blind_write` row with no
`condition` -- which needs no snapshot at all** (`_execute_switch_row` already skips both the
condition check, since there is none, and the self-check, since `blind_write` exists
specifically to bypass R12). The give-up clock for a stalled read
(`EFFECTOR_CONDITION_READBACK_WAIT_S`, 5.0 s) is measured in **sim** time
(`now_sim - cursor.read_first_attempt_sim`), not wall time. If the same connectivity gap that
breaks `read_args` also stalls telemetry (`run_once` returns `[]`, so `runner.last_t_sim` never
advances), the give-up clock freezes right along with the read, and the row is never evaluated --
not a logic bug in the wait/retry arithmetic, a needless dependency on a read the row was never
going to use.

This reproduces both halves of the symptom from one mechanism:

- **The take's silence**: `CONTROLS_TO_PETROVICH`'s very first row needs a run-start snapshot
  (`cursor.snapshot is None`); if that first read stalls, zero rows ever execute, zero writes,
  however long real time passes.
- **The release's mid-channel stall**: `WaitRow` explicitly clears `cursor.snapshot` (Stage 4's
  "once at run start and once again after each wait row"), so the row immediately after a wait --
  here, the K-channel release -- forces a *fresh* read before it can be evaluated, even though
  it too is `blind_write` and needs no snapshot. H-on press+release and K-on press had already
  landed (their own reads, or no-read for the fresh-snapshot case, had succeeded); the very next
  row to need a *new* snapshot is exactly where the log shows the stall starting.

I could not reproduce the exact external trigger (why `read_args` and/or telemetry stalled for
~17 real seconds around this specific restart, and not around `s8`'s) from the DCS-side log
alone -- no body-layer stderr/debug log was kept for this session, the same gap
`debug-2026-11-28-sau-take.md` already flagged for an earlier, related SAU symptom. That is a
transient external condition (a connectivity gap after a DCS/Export reload); the defect this
report fixes is that the engine's own momentary-button rows had no business depending on it in
the first place -- `blind_write`'s whole point, per its own docstring, is "never a blind write
**except here**", i.e. it was already supposed to be independent of readback. The dependency on
`read_args` for these specific rows was an oversight the 2026-11-29 `blind_write` fix did not
close: it made the *self-check* (R12) not gate the write, but left the *snapshot acquisition*
itself gating every row regardless of whether the row's own evaluation would ever look at it.

### Evidence

- `body-layer/src/belief/effector_engine.py`, `advance`'s per-row loop (pre-fix lines ~605-671):
  `if cursor.snapshot is None: try: values = client.read_args(...)` ran unconditionally, before
  the row was even fetched/inspected -- read in full, confirmed no branch skipped it for
  `blind_write`/no-condition rows or for `WaitRow`.
- `config/sequences/mi-24p/controls-to-player.md` / `controls-to-petrovich.md`: every `SwitchRow`
  in both files is `blind_write=True` (confirmed in `effectors.toml`), with no `condition`
  anywhere, and every press is followed by `wait_s(0.5)` then the matching release -- the exact
  shape the fix targets.
- `s6`/`s7`/`s8` `aircraft_layer_debug.log` cockpit-switch/flight-cmd timelines, read in full for
  the take/release windows in each, to establish the s6->s7 (broken) vs. s7->s8 (working)
  comparison and rule out the epoch/"ended holding controls" candidates the coordinator raised.
- `body-layer/tests/test_effector_engine.py::test_blind_write_writes_even_on_unknown_readback`
  (pre-fix): asserted the write was held back across two `advance` calls spanning
  `EFFECTOR_CONDITION_READBACK_WAIT_S` -- i.e. the *old* test itself documented the exact
  behaviour this report identifies as the defect. Re-run against the pre-fix engine, the three new
  tests below (`test_blind_write_writes_even_on_unknown_readback` as rewritten,
  `test_blind_write_never_waits_on_a_failing_readback`,
  `test_blind_write_press_then_release_survives_a_frozen_sim_clock`) all fail (RED) -- confirmed
  by `git stash`-ing the engine change alone and re-running.
- Knowledge graph (`gq.sh`) queried first per the coordinator's addendum; it surfaced
  `notes/mission-start-and-reset-patterns-bl-15.md` (the `init=False` reset trap) and
  `body-layer/ROADMAP/BL-15.md`, both read -- neither covers this engine-level defect (predates
  `blind_write`, 2026-11-29). `memory-search.py` found no prior record of this specific mechanism.

### Fix Applied

`body-layer/src/belief/effector_engine.py`, `advance`:

1. **Trigger-run pass**: moved the row fetch (`row = rows[cursor.row_index]`) *before* the
   snapshot-acquisition block, and gated that block on a new `needs_snapshot` check:
   `isinstance(row, SwitchRow) and (row.condition is not None or effector_def is None or not
   effector_def.blind_write)`. A `WaitRow`, or a `SwitchRow` whose own effector is `blind_write`
   with no `condition`, now skips the read entirely and goes straight to row evaluation (with
   whatever `snapshot`/`snapshot_sim` the cursor already happens to carry, which `_execute_
   switch_row` already tolerates being `None` for exactly this case). The `effector_def` lookup
   this needs is reused by the `SwitchRow` branch below it rather than re-fetched.
2. **Ad hoc pass** (`request_write`/`EffectorRunState.ad_hoc_runs`, `[[BL-17]]` D20): same fix,
   narrower condition since an ad hoc target never carries a `condition` at all (D20's own shape)
   -- `if snapshot is None and not ad_hoc_effector_def.blind_write:` guards the read instead of
   `if snapshot is None:` alone.

This is the smallest change that removes the dependency: it does not touch the give-up/retry
arithmetic itself (still correct and still exercised by the non-`blind_write` tests), does not
touch `_execute_switch_row` (already correct for a `None` snapshot on this path), and does not
reintroduce the bounded-retry mechanism removed 2026-11-29 (`SAU_TAKEOVER_RETRY_WINDOW_S`) -- that
removal's own reasoning (re-firing a trigger re-presses every channel from row 1, which the user
explicitly rejected, 2026-11-29: "once per channel per take ... no repeats") stands untouched;
this fix makes the single fire itself no longer depend on a read it never needed, rather than
adding a second mechanism to paper over it.

### Verification

- New/updated tests, `body-layer/tests/test_effector_engine.py`:
  - `test_blind_write_writes_even_on_unknown_readback` (rewritten) -- a `blind_write`/no-condition
    row now writes on the *first* `advance` call even with every read failing, with zero
    `read_args` calls ever made.
  - `test_blind_write_never_waits_on_a_failing_readback` (new) -- 50 `advance` calls with reads
    always failing and `now_sim` frozen at `0.0` the whole time (the exact sortie-7 shape: a
    connectivity gap that also stalls sim time) -- the row still writes on the very first call.
  - `test_blind_write_press_then_release_survives_a_frozen_sim_clock` (new) -- the real
    press -> `wait_s(0.5)` -> release shape from `controls-to-player.md`, reads always failing:
    press lands on call 1, release lands on call 2 (once the wait elapses), zero reads ever
    issued -- this is the mid-sequence stall from the log, reproduced and fixed.
- `body-layer/tests/test_body.py::test_hand_back_presses_sau_on_through_a_readback_timeout`
  (updated) -- previously had to advance sim time past `EFFECTOR_CONDITION_READBACK_WAIT_S`
  before the three SAU-on presses would land with `read_args` failing; now asserts they land
  immediately with zero `read_args` calls ever made (a stronger, now-correct claim). Removed the
  now-unused `EFFECTOR_CONDITION_READBACK_WAIT_S` import this left behind (`ruff check` caught it).
- Confirmed RED on the pre-fix engine: `git stash`-ed `effector_engine.py` alone, re-ran the three
  tests above (`test_blind_write_writes_even_on_unknown_readback`,
  `test_blind_write_never_waits_on_a_failing_readback`,
  `test_blind_write_press_then_release_survives_a_frozen_sim_clock`) -- all three fail against the
  pre-fix code; `git stash pop` restored the fix, all three pass (GREEN).
- `ruff format --check src tests`: clean (236 files).
- `ruff check src tests`: clean, after removing the one unused import `ruff check` flagged.
- `cd body-layer && .venv/bin/mypy src`: clean, 96 files.
- Full suite, in-process, no live DCS needed: `PYTHONPATH=src:../world-model/src .venv/bin/python
  -m pytest tests -q -n auto -p no:cacheprovider` -- **3954 passed, 4 xfailed**, no regressions
  (the scattered "background brain reply poll failed (retrying)" lines are expected log noise from
  unrelated brain-client tests).
- No live-DCS acceptance of this specific fix was run (no access to a live sortie from this
  session) -- the fix is engine-level and unit/integration-tested against the exact failure shape
  the logs show; a re-fly to confirm the live symptom is gone is recommended but not performed
  here. Did not touch any Lua (`aircraft-layer/dcs-export/`) -- the fix is entirely
  `belief.effector_engine.advance`'s own read-gating logic in `body-layer/`.
