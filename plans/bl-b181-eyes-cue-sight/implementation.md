# BL-B181 implementation (self, non-agentic)

Video game add-on context: Petrobrain is a hobby add-on for the DCS World flight-simulation video
game; Petrovich is a simulated crew member, nothing here touches real hardware.

## Decision coverage (`body-layer/ROADMAP/BL-B181.md`)

| User decision | Where | Test |
|---|---|---|
| 1 Eyes/binoculars see it → sight at current angles | `sight_head.select_sight_goal` `cue` row; `body._sight_lock_eye_seen` restarts the lock search | `test_sight_head.py` cue tests; `TestSightLockEyes::test_eyes_seeing_it_brings_the_sight_back_with_a_fresh_search`; `TestSightLockEyeSeen` |
| 2 OBSERV off / outside slew limits → eyes; one optic | `optic_policy._decide_sighting_locked` eyes branch; post-guidance clamp in `decide` | `test_head_not_free_…`, `test_believed_target_outside_the_gimbal_…`, `test_a_tracked_target_leaving_the_gimbal_…`, `test_a_standing_guidance_grant_does_not_put_the_sight_back` |
| 3 Silent | no speech added | — |
| 4 Eyes and/or binoculars | eyes optic = least capable of unaided/binoculars | `test_head_not_free_…[300/3000 m]`, `test_the_two_eyes_optics_differ_by_range` |
| 5 Not detected in limits → sight until timeout, then eyes | `SIGHT_LOCK_SEARCH_TIMEOUT_S` 12 s | `test_search_keeps_the_sight_until_the_timeout_then_eyes`, `test_the_search_clock_does_not_run_while_the_head_is_not_free` |

## Limits

- With OBSERV off the lock is not reached (`home_phase` SCANNING); the existing guidance cap keeps
  that case on binoculars, as before. Eyes-only applies once OBSERV is on.
- "Tracking." is still said when the sight re-acquires (earlier user rule, on target).
- Changed fixture: one existing lock test's believed elevation moved from −20° to −12° (inside the
  −15° gimbal limit), since below the limit is now the eyes branch.

## Checks

- `.claude/scripts/subproject-checks.sh body-layer --verify`: ALL CHECKS PASSED (3415 passed).
- `.claude/scripts/fast-tests.sh --full body-layer`: 4866 passed, 4 xfailed.
- `tools/generate_defaults.py --write`: `SIGHT_LOCK_SEARCH_TIMEOUT_S = 12.0` added.
- One unrelated timing flake seen once in a parallel run
  (`test_mission_reading_client.py::test_request_full_polls_until_done_and_deposits_each_state`);
  passes alone 3/3.
