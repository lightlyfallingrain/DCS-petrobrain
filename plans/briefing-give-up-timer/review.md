### Review Summary

Branch `fix/briefing-give-up-timer`, tip `dc364a9b` (merged `--ff-only` into this worktree from base
`main`@`0da822ea`, which was a strict ancestor on a clean tree). Petrobrain is a DCS World video-game
add-on; nothing here controls real hardware.

Live defect: `belief/briefing.py`'s give-up timer anchored `resolving_since_wall` only at the
full-run request, so every real mission reading (minutes long) was abandoned at
`MI_UNREACHABLE_GIVE_UP_S` (30 s) even while the MI service was answering every 2 s status poll. Fix:
`_apply_status_result` now restarts `resolving_since_wall` on every status answer while
`state.phase == "running"`. Bundled in the same branch: a once-per-key stale-schema warning in
`mission-interpreter/src/service/store.py` (was flooding the console twice per poll), and run-progress
logging (`_stage` context manager in `player_intent/main.py`, queued/started/done lines in
`service/runs.py`) per the user's "it's good to see what it is doing" request.

**Correctness of the timer fix, traced against the plan.** `plans/bl15-mission-start/plan-stage2.md`
("Constants checked") states the intent directly: `MI_UNREACHABLE_GIVE_UP_S` bounds how long the
*service* may go unreachable while a cold-start run is pending — not how long a model run may take.
The shipped Stage 6 code anchored the clock at the request instead, which is the bug; this fix
realigns the code with the plan's own stated intent, it does not change the intent.

- The restart is correctly gated to `state.phase == "running"` — it cannot leak into `"lookup"`
  (a different timer, bounded by the route fetch, per `_apply_give_up_timer`'s own docstring and the
  `on_ground`-conditioned "unable" there) or into `"route_only"`/`"ready"`/`"failed"` (none of which
  set `resolving_since_wall` in the first place).
- `status_result` is only ever applied when `status_result.key == state.key` (checked in
  `advance_briefing_state` before `_apply_status_result` is called), so a stale/other-key answer
  cannot restart the current key's clock — covered by the new
  `test_row9_status_for_other_key_does_not_restart_the_clock`.
- Traced that a `"running"`-phase status result can only exist for a key that actually has a pending
  full run (`request_full_key` is issued exactly once, from `_apply_route_result`'s cold branch, at
  the same moment `resolving_since_wall` is first set) — there is no path where a stray status
  answer restarts a clock for a key that never asked for a run.
- `"awaiting_answers"` is included in the restartable states by design, not an oversight: if the
  player never answers the console questions on the ground, the clock no longer gives up — but
  that's not a hang, because lift-off (`finish_sent`/`finish_without_answers_key`, existing Co-moving
  row 10) is the actual exit from a stuck awaiting-answers run, independent of this timer. Confirmed
  this is what the plan's row 9/row 10 split already intended, not a new gap introduced here.
- New test `test_row9_mi_answers_keep_a_long_run_alive` exercises the real failure mode (repeated
  `queued`/`running`/`awaiting_answers` answers past the old 30 s bound, then a 1000 s silence from
  the *last* answer) and is a real behaviour test, not decorative — it fails against the pre-fix code
  (mutated locally by re-reading the pre-fix diff: the old code read `state, mission_reading,
  status_result, events` with no `now_wall` thread-through, so the clock could never be restarted).

**Stale comment check.** `BriefingState.resolving_since_wall`'s own field docstring (not touched by
this diff) still reads "Reset to the current call's `now_wall` on every phase entry into either
state... `None` otherwise" — that was fully accurate before this fix and is now incomplete: the field
is also rewritten on every status answer while already `"running"`, which is the whole point of the
fix. This is exactly the field whose behaviour this bug was about, so a reader checking "when does
this reset" against the dataclass docstring (the first place to look) gets the stale half of the
story. Minor, but worth fixing given how directly it bears on the defect being fixed.

**Bundled logging changes.** `_stage` (new context manager, `player_intent/main.py`) does not log a
"done"/"failed" line on an exception mid-stage — by design, no `try/finally` — but this is not a
masking concern: `service/runs.py`'s `_run_one` already wraps the whole `interpret()` call in
`except Exception` with `logger.exception(...)`, so a mid-stage failure is still logged with a full
traceback, just without a stage-scoped "done" line. Acceptable as a progress-logging helper, not a
failure-reporting one.

`ReadingStore._stale_warned` (new instance set) grows by one entry per distinct key ever seen with a
stale schema version, for the lifetime of the service process, and is never pruned when a key's
reading is later overwritten with a current one. In practice this set is bounded by the number of
distinct missions flown with a pre-upgrade stored reading before this build, and a service restart
clears it — not a leak worth gating the fix on.

**Tuning / vocabulary / provenance checks.** No new behaviour-affecting constant was introduced (the
existing `MI_UNREACHABLE_GIVE_UP_S` is reused, not redefined); no spoken vocabulary or STT-prompt
change; no coordinate math; no DCS-internals claim added without `research/` backing; no write to the
DCS install; no raw dataset staged.

**Checks run** (venvs symlinked from the main checkout into this worktree, not committed):
- `body-layer`: `ruff check`/`ruff format --check` clean; `mypy src` clean (102 files); `fast-tests.sh
  body-layer` → 480 passed.
- `mission-interpreter`: `ruff check`/`ruff format --check` clean; `mypy src` clean (42 files);
  `fast-tests.sh mission-interpreter` → 67 passed, 2 skipped.

### Required Fixes
- Update `BriefingState.resolving_since_wall`'s field docstring (`body-layer/src/belief/briefing.py`,
  around line ~140) to state that it is also restarted by `_apply_status_result` on every status
  answer while `"running"`, not only on phase entry — the comment is the first place a future reader
  checks for "when does this reset," and it is now wrong about the exact mechanism this branch fixed.

### Optional Refinements
- `ReadingStore._stale_warned` could be cleared for a key in `save_reading` so a key that goes
  stale again after being refreshed would warn once more — not worth doing now, the set's growth is
  harmless in practice (optional).
- `_stage` could log a "failed (%.1fs)" line on exception via `try/except` re-raise, for symmetry
  with the "done" line and a tighter progress trace in `mi-run-worker` logs — optional, since the
  existing `logger.exception` in `runs.py` already reports the failure with full context.

### Verdict
APPROVED WITH MINOR FIXES

### Review Confidence
Full read — plan cross-check, full diff read, state machine traced by hand (lookup vs running
phases, key-gating, lift-off exit path), all four touched subprojects' checks run and passing.
