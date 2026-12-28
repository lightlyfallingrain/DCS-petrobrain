# BL-B183 — self-review (not independent)

Petrobrain is a single-player DCS World video game add-on; nothing controls real hardware.

- **Role:** self-review (non-agentic workflow, user 2026-12-28). Not a substitute for independent DoD.
- **Revision:** the commit this file lands in, on `feature/mode1-switch-hold` from `main` `252246b0`.
- **Verdict:** pass, two live unknowns.

## Evidence

- `subproject-checks.sh body-layer --verify`: all passed (3645 fast tests).
- `fast-tests.sh --full body-layer`: 5170 passed, 1 failed:
  `test_mission_reading_client.py::test_request_full_polls_until_done_and_deposits_each_state`.
  File untouched; 3/3 passes alone. Timing flake.
- New tests: `tests/test_mode1_switch_hold.py` (16), four poll-loop tests in `tests/test_body.py`
  (entry plus correction of what stays on; no correction when all off; handover once, no SAU B,
  nothing after; no hold without the switches in the registry).

## Checked

- Entry, correction and handover go through the existing effector engine (`enqueue_table`), one
  table at a time. Running and waiting tables both stay in `table_queue`, so a correction never
  overlaps a hold table.
- Retry gap counts from the last hold table's end, so a stale feed reading does not trigger a press
  twice.
- Corrections only press OFF buttons and switch OFF. A wrong lamp arg costs repeated OFF presses
  (logged at INFO every ~2 s), never an ON.
- No speech. `seat-pilot` is unchanged: with Petrovich flying it switches nothing.
- Mission reset clears `mode1_hold_last_busy_sim` (re-run `__init__`).
- Tuning: `MODE1_HOLD_RETRY_S` 2.0 s (0.5–10 s), defaults regenerated.

## Open (live, only by agreement)

- SAU lamp args 279/281/294/296 are DCS-BIOS values, not checked against the install.
- Whether operator-seat switches (667/666) can be clicked from the pilot seat, and the reverse.

## Next

User decides: merge on self-review, or independent DoD first.
