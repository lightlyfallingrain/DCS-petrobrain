# WM-M12 independent review

**Reviewer verdict: NEEDS REVISION** at `ada10b2c3` on `feature/wm-b21`. Reviewed the WM-B21 branch through WM-M12, including the cold-start priority, trace and depth throttle added after the original self-review. Petrobrain runs in the single-player DCS World flight simulator.

## Required findings

1. **High — A mission switch can write terrain into the wrong theatre's persistent probe store.** `world-model/src/gather/runner.py:137` opens the store from one mission-start read, then sends a request and accepts the reply by sequence alone at lines 236–255. The Hook request and answer carry no mission or theatre identity. A switch between the initial read and Hook execution can therefore return valid terrain from the new theatre for lattice indices planned in the old one. A stub that switches from Syria to Caucasus in `send_gather` yielded `STORED` and wrote two coverage rows to the Syria store. Bind the request and accepted answer to the mission that supplies the planner state and prove a switch creates neither samples nor coverage in the prior store.
## Accepted fresh-start scope

The owner plans to delete the per-theatre databases and start from scratch once gathering works. Read-only v1 compatibility and recovery from an interrupted v1 migration are outside acceptance for that rollout. The wrong-theatre write remains a blocker for fresh stores.

## Verification

- 37 world-model gather and multi-theatre API tests, 25 aircraft-layer gather tests, and 7 dcs-coords snail-cell tests passed independently. Hook Lua 5.1 syntax and feature diff whitespace passed.
- The passing tests cover request bounds and relay, M2 ordering and coverage, M3 cold start, M4 throttle, and the normal v1 writer migration. The mission-switch reproduction is separate from the passing suite.
- Full branch suites and live DCS sampling were outside this review's verification. P1 remains the source of live frame-cost and throttle calibration evidence.

Next action is to fix the mission-switch finding, cover it with a regression test, and return the revised branch for review.
