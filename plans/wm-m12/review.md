# WM-M12 review

**Self-review verdict: PASS** for the finding-1 fix at `6832f7e1` on `feature/wm-b21`. Self-review, not independent; the independent verdict at `ada10b2c3` was NEEDS REVISION with finding 1 as the only remaining blocker. Petrobrain runs in the single-player DCS World flight simulator.

## Resolved findings

1. **High — mission switch could write terrain into the wrong theatre's store.** Resolved. The Hook reads `env.mission.theatre` in the same `"scripting"` `dostring_in` call as the heights and answers `<seq>|<theatre>|…`. The gatherer stores an answer only when its theatre equals the store's; a switched or unreadable theatre writes no samples or coverage, leaves the cell queued and logs a `discard` trace record.
   - Same source as the store's theatre: the mission-start hook reads the identical expression in the same Lua state, so a match is exact for every `THEATRE_PROJECTIONS` key (`Syria`, `Afghanistan`, `Caucasus`, all `[A-Za-z0-9_]`).
   - A non-matching sanitised name fails safe: discarded, visible in the trace, never stored.
   - Regression: `test_loop_stores_nothing_from_a_switched_mission` (Caucasus and unreadable) proves no samples or coverage in the prior store; the Lua harness covers the same-call read, sanitising and the unreadable case; the parser refuses malformed or over-long theatres.

## Accepted fresh-start scope

The owner plans to delete the per-theatre databases and start from scratch once gathering works. Read-only v1 compatibility and recovery from an interrupted v1 migration are outside acceptance for that rollout.

## Verification

- world-model full suite: 654 passed, 3 skipped.
- aircraft-layer full suite: 2398 passed, 1 skipped, 12 xfailed, 1 failed. The failure, `test_flight_control_one_law_gate.py::test_the_one_laws_writes_match_the_historical_samples` (1e-12 drift in a frame-loop sample), fails identically on `main`; the branch does not touch flight control.
- Hook Lua 5.1 syntax (`luac5.1 -p`) and the LuaJIT harness pass; fix diff whitespace clean.
- Live DCS sampling not run; P1 remains the source of frame-cost and throttle calibration evidence.

Next action: owner decides between independent re-review of the fix and integrating on this self-review.
