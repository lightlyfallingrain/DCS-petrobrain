# WB-2..WB-5 branch self-review

Role: self-review of the whole branch (non-agentic workflow; not independent, not DoD).
Revision: `103ee55f` on `feature/wb-2-lifecycle`, based on `experiment/codex` `90a38083` (up to date).
**Verdict: CHANGES REQUIRED** (F1, F2). Stage verdicts in each plan's `review.md` stand.

## Checks

| Check | Result |
|---|---|
| `subproject-checks --verify` aircraft-layer / audio-adapter | passed (799 / 914 fast) |
| `subproject-checks --verify` body-layer | lint/format/types passed; 4103 passed, 1 failed: `test_mission_reading_client::test_request_full_polls_until_done_and_deposits_each_state` (untouched by the branch; drained `done` before `running`), 5/5 pass alone. Same flake as WB-4's review |
| Full suites | not rerun: code unchanged since the stage reviews (aircraft-layer `58eb5cf4`, audio-adapter `f4749621`, body-layer `30d7e81f`); rerun after fixes |
| F1 reproduction | stubbed hook (`test_wingman_hook._run`): fly goal 5, 11 s silence, resend goal 5 → `setTask` then `resetTask` only, never reapplied |

## Findings

- **F1 (defect, hook).** After a release, a resend of the same `goal_id` only refreshes `lastSeen`;
  the goal is never reapplied. The wingman flies formation while body-layer holds and reports the
  goal. Release runs on model time, resends on wall time (1 s), so it trips at high time
  acceleration or a body-layer poll stall of 10 s. Fix: release clock on `DCS.getRealTime()`, and
  forget the goal on release (`goals[number] = nil`) so a resend reapplies it. Add the test.
- **F2 (wrong claim, WB-5).** Plan, review and `Wingbrain.belief` docstring say the store updates
  before wingbrains tick. `wingbrain_manager.poll` runs before `runner.run_once` (`body.py`
  ~7335 vs ~7400): wingbrains see belief one poll old. Harmless until WB-7 reads it. Fix: move the
  wingbrain poll and trigger dispatch after `run_once`.
- **F3 (behaviour, user).** Shipped `wingman-damaged` says "I'm hit." on every `life` drop; a
  burning unit repeats it each tick. Already "watch in flight"; a cooldown is cheap.
- **F4 (invariant, user).** `wingman-lost` is DCS truth; Petrovich says "Number 2 is down." even
  when he could not have seen or heard it. U5 approved the trigger; the knowledge bound was not
  discussed.
- **Nit.** `wingman-separated` also checks during `rejoin`, so it fires the tick a distant
  wingman is told to rejoin (plan: "no goal"). No shipped rule binds it.
- **Nit.** A failed goal chunk (`ERR|…`) is still recorded as applied; resends do not retry.

## Not verified

No live flight (none agreed). Deploy needs: hook copied + DCS restart, collector, audio-adapter,
capture, body-layer restarts; `en_US-ryan-medium` downloaded.
