### Review Summary

Re-review of the change-request fix round on `feature/mi-brief-nav-edit`
(`a6ddd3d9..84fc07d8`, three commits: `9bd82562` cache+cap, `fae2da22` sequence guard,
`84fc07d8` roadmap/log). DCS World video game add-on (Mi-24P), single-player; nothing here
touches real hardware.

**Worktree note:** this worktree's `HEAD` (`e76afb3e`, `main`'s tip) was a strict ancestor of
`84fc07d8` with a clean tree, so fast-forwarded in place (`git merge --ff-only`); no other
worktree touched.

Addresses performance-review.md items 1 and 4, and security-review.md's `[[MI-B9]]`, per
`implementation.md`'s "Fix round" section.

**WP0 MGRS cache (performance item 1):** `RunManager._wp0_mgrs_cache` is a `dict[str, str | None]`
guarded by the same `_records_lock` the manager already uses for `_run_seq`/`_current_key` — no
new lock, consistent discipline. `wp0_mgrs(key, resolver)` checks the cache under the lock,
releases it, calls the (blocking HTTP) resolver outside the lock, then re-takes the lock to store
— correctly avoids holding the lock across a network call; the documented race (two near-
simultaneous misses both calling the idempotent resolver once) is harmless and explicitly called
out. `announce_mission_start` pops the key's cache entry in the same `with self._records_lock`
block that bumps `_run_seq`, so a new `PUT` of the same key (a new run, Decision U1) invalidates
atomically alongside the existing invalidation event — keyed per mission key, not global, and
confirmed per-key-isolated by `test_wp0_mgrs_cache_is_per_key`. `recompute_nav_table` no longer
calls `_mgrs_for` itself; the caller (`_handle_post_nav_recompute`) resolves once via
`manager.wp0_mgrs` and threads the value in as a required parameter. Verified end to end against
a real counter (`test_nav_recompute_second_call_does_not_re_resolve_wp0`): first call resolves,
second call for the same key does not, a new `PUT` does again.

**Sequence/AbortController guard (performance item 4):** both the debounced
(`scheduleNavRecompute`) and immediate/structural (`runNavRecomputeNow`) edit paths funnel through
the single `runNavRecompute`, so the guard covers both as claimed. Each call increments
`navRecomputeSeq`, aborts any prior in-flight request via `AbortController`, and the response
handler drops anything older than `navRecomputeLatestApplied` before applying it — closing the
out-of-order race the performance review flagged (two rapid structural edits). The abort's own
rejection (`AbortError`) is caught and silently ignored in `.catch`, before the existing
"surface as a page error" fallback runs — confirmed an aborted fetch cannot reach the error path.
`textContent`-only rendering is unchanged.

**Row cap (`[[MI-B9]]`):** `_MAX_NAV_EDIT_WAYPOINTS = 500` is checked inside
`_parse_nav_edit_waypoints`, which runs (and can return a `400` before the handler proceeds) prior
to building `world_client`, resolving `wp0_mgrs`, or calling `recompute_nav_table` — read the
handler's own control flow (`service/server.py` lines ~456–483) to confirm the ordering directly,
not just the diff: `raw_body` → `json.loads` → `_parse_nav_edit_waypoints` (row cap here, early
return on `ValueError`) → only then `wp0`/`world_client`/`wp0_mgrs`/`recompute_nav_table`. No
per-row world-model call is reachable for an oversized array.
`test_nav_recompute_rejects_an_oversized_waypoint_array` exercises this end to end against the
real HTTP server and asserts `400`.

**Scope:** diffed `a6ddd3d9..84fc07d8` directly — touches only
`mission-interpreter/src/service/{nav_edit,runs,server}.py`,
`mission-interpreter/static/index.html`, `mission-interpreter/tests/{conftest,
test_service_nav_edit,test_service_runs,test_service_server}.py`,
`mission-interpreter/ROADMAP/{MI-B9,mission-interpreter-roadmap}.md`, and
`plans/mi-brief-nav-edit/implementation.md`. Nothing outside the three findings' scope changed;
no new behaviour-affecting constant beyond `_MAX_NAV_EDIT_WAYPOINTS`, which is a protocol bound
(request-shape guard, not something Petrovich does), correctly left a bare constant per the
tuning rule's own exemption, with its own comment naming where 500 comes from (an order of
magnitude above any real route, same shape as world-model's `_MAX_KIND_FILTERS`). MI-B9 marked
done with the fixing sha, consistent with the roadmap-entry convention.

**Tests:** all five new/updated tests are meaningful, not decorative — three unit tests on
`RunManager.wp0_mgrs` (resolve-once, invalidate-on-new-run, per-key isolation), one end-to-end
HTTP test using a real request counter (not a mock assertion) to prove the cache actually
prevents a second round trip, and one end-to-end rejection test for the row cap. The existing
`test_service_nav_edit.py` call sites were updated for the new required `wp0_mgrs` parameter with
a constant matching the fixture's own fake-server answer for WP0's coordinates — correct, not a
coincidental pass.

**Checks run** (mission-interpreter; `.venv` did not exist in this worktree and was created per
`mission-interpreter/CLAUDE.md`'s reinstall recipe before any check could run):
- `ruff format --check` — pass (82 files already formatted)
- `ruff check` — pass
- `cd mission-interpreter && .venv/bin/mypy src` — pass, 51 source files, no issues
- `.claude/scripts/fast-tests.sh mission-interpreter` — 296 passed, 3 skipped

All numbers match `implementation.md`'s own claims for the fix round exactly.

### Required Fixes

None.

### Optional Refinements

None beyond what was already recorded as optional in `plans/mi-brief-nav-edit/review.md` (the
`/mgrs_to_position` bbox-`None` edge case and the world-model-side `isfinite` convention gap) —
neither touched by this fix round, neither re-opened here.

### Verdict
APPROVED

### Review Confidence
Full read — read both performance-review.md (items 1 and 4) and security-review.md's `[[MI-B9]]`
finding, the `MI-B9.md` roadmap entry, implementation.md's "Fix round" section, and my own earlier
review.md; read the full diff of all three commits in the target range; independently traced the
server handler's control flow (not just the diff) to confirm the row cap is checked before any
world-model call is reachable; ran the full format/lint/type/fast-test sequence for the touched
subproject and confirmed the numbers against implementation.md's claims.
