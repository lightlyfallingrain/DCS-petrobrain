# WM-M12 independent review

**Reviewer verdict: NEEDS REVISION** at `ada10b2c3` on `feature/wm-b21`. Reviewed the WM-B21 branch through WM-M12, including the cold-start priority, trace and depth throttle added after the original self-review. Petrobrain runs in the single-player DCS World flight simulator.

## Required findings

1. **High — A mission switch can write terrain into the wrong theatre's persistent probe store.** `world-model/src/gather/runner.py:137` opens the store from one mission-start read, then sends a request and accepts the reply by sequence alone at lines 236–255. The Hook request and answer carry no mission or theatre identity. A switch between the initial read and Hook execution can therefore return valid terrain from the new theatre for lattice indices planned in the old one. A stub that switches from Syria to Caucasus in `send_gather` yielded `STORED` and wrote two coverage rows to the Syria store. Bind the request and accepted answer to the mission that supplies the planner state and prove a switch creates neither samples nor coverage in the prior store.
2. **High — Existing v1 probe stores disappear from read-only position queries until a writer opens them.** `world-model/src/probe_store/schema.py:159` now requires v2. `world-model/src/query/describe.py:566` catches that rejection and detaches the existing store, silently losing its authoritative samples and falling back to base data. The migration runs only via the writer, while the supported API and direct query paths can run independently. Reproduced the exact v1 rejection against a v1-shaped SQLite store. Preserve read compatibility for the unchanged sample and chunk tables, or provide an explicit supported upgrade that precedes queries. Test reading pre-existing v1 probe data without starting the gatherer.
3. **Medium — An interrupted additive migration cannot retry.** `world-model/src/probe_store/schema.py:132` runs the table DDL via `executescript` before updating and committing the version row. If the process stops in that gap, the file has a v2 table with a v1 version and reopening raises `table cell_coverage already exists`. Reproduced by committing the DDL alone, then rerunning migration. Make table creation and the metadata update atomic and account for reopening the intermediate state.

## Verification

- 37 world-model gather and multi-theatre API tests, 25 aircraft-layer gather tests, and 7 dcs-coords snail-cell tests passed independently. Hook Lua 5.1 syntax and feature diff whitespace passed.
- The passing tests cover request bounds and relay, M2 ordering and coverage, M3 cold start, M4 throttle, and the normal v1 writer migration. They do not cover the three failure paths above.
- Full branch suites and live DCS sampling were outside this review's verification. P1 remains the source of live frame-cost and throttle calibration evidence.

Next action is to fix the three findings, cover their failure paths with regression tests, and return the revised branch for review.
