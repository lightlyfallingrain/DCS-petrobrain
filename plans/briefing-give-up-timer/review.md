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

---

## Re-review (1f025200)

Branch `fix/briefing-give-up-timer`, diff `ea3c414c..1f025200` (the tip was checked out in the
feature worktree `/Users/sg/Code/DCS-petrobrain-briefing-timer`, so this pass was verified against
an isolated `git archive 1f025200` snapshot before the ff-only merge below; checks below were run
twice — once against the snapshot, once after the fast-forward landed the identical content in this
worktree). DCS World video-game add-on; nothing here controls real hardware.

**1. `ceb68813` — required doc fix.** `BriefingState.resolving_since_wall`'s docstring now reads
"...and again on every MI status answer for this key while `"running"` (so the bound measures MI
silence, not run length -- 2026-12-07)..." — states the exact mechanism the original fix added, in
the field's own docstring, the first place a reader checks. **Closes the required fix.**

**2. `1f025200` — group names dropped from world-model search.** `_enrich_group` now builds
`WorldRef(position=client.get_describe_position(...), name_matches=())` instead of calling
`_world_ref_for` (which ran `find_place_by_name` on the group's name). Trigger zones are untouched
and still search. Measured cost cited (~0.8 s/call, ~350 lookups, ~5 min on a real Syria mission) is
consistent with one `find_place_by_name` call per named entity at that rate. Docstring and module
header updated to match (`enrich.py`'s module docstring bullet now says "per named `TriggerZone`
(never a `Group`...)").

**Consumer sweep for `group.world_ref.name_matches == ()` (now always empty for groups):**

- `schema/build.py` `_build_important_locations` — **this is the required fix below**, not a
  benign fallback. See below.
- `schema/briefing_facts.py` `_place_name` — only ever called on *route-point* `world_ref`s
  (`_departure_field_name`, the leg `from`/`to` names, the bullseye synthetic `WorldRef`) and the
  trigger-zone path is untouched; route points never searched names even before this change (the
  pre-existing module docstring's scope list already excluded them), so `_place_name`'s
  name-matches-then-nearest-settlement fallback behaves exactly as it did before this diff. No
  group-derived call site exists here. Correct — a departure field or leg endpoint falls back to
  nearest settlement, which is the right behaviour for a point on a route, independent of this
  change.
- `runtime/compile.py` `_build_route`/`_build_key_locations` — read `name_matches` off
  `EnrichedRoutePoint.world_ref` (route points, unaffected) and off `ImportantLocation.world_ref`
  (only ever a trigger zone now, see below) — `_first_place_name` returns `None` cleanly on `()`,
  no crash, no wrong value.
- `synth/prompts.py` — no reference to `world_ref`/`name_matches` at all (confirmed by grep); not a
  consumer.

**Required fix — the `unit_group` branch in `_build_important_locations` must be removed, not just
left dead.** User direction, 2026-12-07, stated directly during this re-review: *"A group of units
can be important information, but it is never *world* data. It cannot be queried from world model.
A nearby village or other landmark is world data and can be queried from world model, but that is a
different thing."* That is: searching a group's name against world-model was conceptually wrong for
`important_locations`, not merely slow — a group's importance is mission data (crew-available
groups, friendly flights), its surroundings are `describe_position`'s job, and neither is
`find_place_by_name` on a callsign.

This diff made the branch permanently dead (`group.world_ref.name_matches` is now always `()`) but
left it in place, along with the vocabulary it implies:

- `schema/build.py` `_build_important_locations` still has `if group.world_ref is not None and
  group.world_ref.name_matches:` building a `kind="unit_group"` `ImportantLocation` — unreachable
  code now, and conceptually the wrong mechanism per the user's statement above even when it was
  reachable.
- `schema/understanding.py` `ImportantLocation.kind: str  # "unit_group" | "trigger_zone"` and its
  class docstring ("A named `Group`/`TriggerZone` whose `world_ref.name_matches` is non-empty") are
  stale in both directions: the type comment still advertises a kind that can never occur, and the
  docstring still asserts groups populate this.
- `test_schema_understanding.py::test_important_locations_only_from_named_matches_not_route_waypoints`
  was loosened from (implicitly) expecting both kinds to `assert location.value.kind in
  ("unit_group", "trigger_zone")` — written to tolerate a branch that can never fire, rather than
  proving it can't. A test that accepts a value its own code can no longer produce is not proving
  anything about that value.

Fix: delete the group loop in `_build_important_locations` (keep only the trigger-zone loop),
narrow `ImportantLocation.kind` to the literal `"trigger_zone"` (or drop the type comment's
alternation) and its docstring to "A named `TriggerZone`...", and tighten the test assertion to
`== "trigger_zone"`. `plans/mi3-mission-understanding-schema/plan.md`'s line citing
`kind="unit_group"|"trigger_zone"` is a historical plan record from an earlier stage and does not
need editing (supersession is marked by this review entry, not retroactive plan surgery), but any
*current* doc asserting groups are name-searched should go with the code fix — none was found
(`mission-interpreter/CLAUDE.md` and `docs/concept/MISSION_INTERPRETER.md` were checked; neither
makes that claim).

This is scope the Implementer should have caught from its own diff (removing the only producer of a
`kind` value and not removing the consumer branch that depended on it), and it is exactly the kind of
miss this role's own checklist item "no more, no less" scope exists to catch — noting it here as a
miss on this pass rather than letting it ride to Security/DoD.

**Checks run** (venvs symlinked from the main checkout, not committed):
- `mission-interpreter`: `.venv/bin/ruff format --check .` and `ruff check .` clean; `mypy src`
  clean (42 source files); `pytest --collect-only` (224 collected, smoke); `pytest
  tests/test_enrich.py tests/test_schema_understanding.py` (17 passed); full suite
  `-m "not slow"` (220 passed, 4 skipped).
- `body-layer`: `ruff format --check`/`ruff check` on `src/belief/briefing.py` clean; `mypy src`
  clean (102 source files); `pytest tests/ -k briefing -m "not slow"` (45 passed).

### Required Fixes (re-review)
- Remove the now-unreachable, conceptually-wrong `unit_group` branch from
  `schema/build.py::_build_important_locations`; narrow `ImportantLocation.kind`
  (`schema/understanding.py`) to the `"trigger_zone"` literal and update its class docstring;
  tighten `test_schema_understanding.py`'s `kind in ("unit_group", "trigger_zone")` assertion to
  `== "trigger_zone"`. User direction, 2026-12-07: group importance is mission data, never
  world-model-queryable, so the branch was wrong even before it became unreachable.

### Verdict (re-review)
NEEDS REVISION — one required fix (above). `ceb68813`'s doc fix from the prior pass is confirmed
closed; the `1f025200` group/name-search change is otherwise sound (measured cost, correct scope
narrowing, all real consumers checked and behaving correctly on empty `name_matches`) but ships a
dead, conceptually-wrong branch that must come out before this merges.

### Review Confidence (re-review)
Full read — diff read in full, every `name_matches` call site grepped and traced (not just the
changed files), checks run against an isolated snapshot before the ff-only merge and reconfirmed
after.

---

## Re-review (bce7011a)

Branch `fix/briefing-give-up-timer`, diff `74bdb5b1..bce7011a` (one commit,
`bce7011a "MI: unit groups are never important locations (review fix)"`). DCS World video-game
add-on; nothing here controls real hardware. Base was a strict ancestor of this tip on a clean
worktree tree, so the tip was merged `--ff-only` into this review worktree (no snapshot needed);
checks below ran against that merged tree.

**The one required fix from the prior pass is closed, fully, not partially.**

- `schema/build.py::_build_important_locations` — the `unit_group` loop over `_all_groups(enriched)`
  is removed entirely; only the trigger-zone loop remains. `_all_groups` itself is not dead — it is
  still called at line 133 for route/ownship resolution, so this is not a case of removing a branch
  and leaving an unused helper behind.
- `schema/understanding.py::ImportantLocation` — `kind: str  # "unit_group" | "trigger_zone"`
  narrowed to `# "trigger_zone"`; the class docstring now reads "A named `TriggerZone`... Never a
  unit group: units are mission data, not world data (user, 2026-12-07)" — states the rule, not just
  the mechanism, which is the right level for a boundary this is enforcing.
- `test_schema_understanding.py::test_important_locations_only_from_named_matches_not_route_waypoints`
  — the loosened `kind in ("unit_group", "trigger_zone")` is now `kind == "trigger_zone"`, an exact
  assertion that would fail if the dead branch (or any future equivalent) ever produced a second
  kind again. This is the tightened-not-loosened shape the prior review's memory note
  (`feedback_dead_branch_after_producer_removed.md`) names as the thing to check for.
- Grepped `unit_group` across the whole `mission-interpreter/` tree (code and docs): zero hits
  remaining. Grepped every `ImportantLocation`/`.kind` reference outside the two changed files
  (`runtime/compact.py`, the two `__pycache__` binaries) — none branch on the string value, so
  nothing downstream assumed `"unit_group"` could occur.
- The added comment above the trigger-zone loop in `build.py` carries the user's own words verbatim
  ("A group of units can be important information, but it is never *world* data. It cannot be
  queried from world model.") with the date — this is exactly the durable, dated quote this
  project's comment-pruning rule asks to keep, and it is new here rather than pruned, so there is
  nothing to check under "Checking a pruned comment block."

**Scope.** The diff touches only the three files the required fix named, one commit, no unrelated
changes. No new behaviour-affecting constant, no vocabulary change, no coordinate math, no new
DCS-internals claim, no write to the DCS install, nothing staged under `world-model/data/`.

**Checks run** (venv symlinked from the main checkout into this worktree, not committed):
- `mission-interpreter`: `.venv/bin/ruff format --check .` → 91 files already formatted;
  `ruff check .` → all checks passed; `.venv/bin/mypy src` → clean, 42 source files;
  `fast-tests.sh mission-interpreter` (from repo root) → smoke collect-all passed, targeted run
  157 passed / 3 skipped; `pytest tests/test_schema_understanding.py -v -m "not slow"` → 8 passed,
  including the tightened assertion.
- No `body-layer` files changed in this diff, so no `body-layer` checks were re-run for this pass
  (they were run and passed on the prior re-review, and this diff does not touch that subproject).

### Required Fixes (re-review, bce7011a)
None.

### Verdict (re-review, bce7011a)
APPROVED — the required fix from the `1f025200` pass (remove the dead `unit_group` branch, narrow
`kind`, tighten the test) is fully closed with no regression. Nothing else in this one-commit diff
needs changing.

### Review Confidence (re-review, bce7011a)
Full read — diff read in full (one commit, three files), every `unit_group`/`ImportantLocation.kind`
reference in the tree grepped and checked, all mission-interpreter checks run and passing.
