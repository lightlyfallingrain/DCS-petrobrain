---
name: project_hq_chart_layers_stage2_1_2_review
description: RC-4 hq-chart-layers Stage 2.1/2.2 (graticule localiser, paper-sheet assembly, calibration store/routes) reviewed APPROVED WITH MINOR FIXES; the thing to carry forward is the main-branch URL-param collision that still needs resolving at merge, and a reusable technique for proving a raised body cap is actually reachable.
metadata:
  type: project
---

Reviewed `plans/hq-chart-layers/plan.md` "Stage 2, revised (U10/U11)" Stage 2.1/2.2 (commits
`9ef68ac6`/`9134d7c8`/`91365336`) from a worktree whose HEAD had diverged both ways from the
branch tip — used `feedback_diverged_branch_review_via_archive_snapshot.md`'s sibling approach
(checked out a fresh local branch at the target sha directly, since the brief had already
authorised it, rather than archive-snapshotting).

**Real, unresolved issue to track: a merge-time URL-param collision.** `main` already has RC-3's
U56 (`feature/rc3-url-params`, `251daa1b`) — a module-scope `URL_PARAMS`/`URL_TERRAIN`/`URL_TIER`
with a case-insensitive `matchName` + `console.warn` fallback, inside `index.html`'s
`fetchJson("terrains").then(...)`. This branch's Stage 2.2 commit independently added its own
`pageParams = new URLSearchParams(...)` in the *same* function, with a weaker (case-sensitive, no
`?tier=`, no warning) `?terrain=` resolution, plus the new `?calibrate=1`/`&lines=1` reads. Both
branches are individually correct and fully tested; a naive textual merge would leave two
independent `URLSearchParams` readers fighting over the same `populateTiers` call. **Whoever merges
this branch must delete this branch's own `pageParams`/`?terrain=` block and point
`calibrationController`'s `initiallyOn`/`initiallyLines` at `main`'s `URL_PARAMS` instead** — this
is not a defect to fix on this branch now, it is a fact about the merge that needs to be acted on
deliberately, or it regresses `main`'s existing case-insensitive/`?tier=`/warning behaviour
silently.

**Reusable technique: proving a raised cap is reachable, not just bounded.** The deviation
log said "results body cap 2 MiB, not the plan's 256 KiB" (measured, documented). The existing
test suite only proved the *upper* bound (just over 2 MiB -> 400); nothing proved a body between
the old 256 KiB and the new 2 MiB actually succeeds, which is the entire point of raising the cap.
Spun up the real `RasterChartViewerServer` test fixture directly (not pytest, a standalone script)
and `PUT` a ~270 KB valid-shaped document — got 200. This is the same shape as the body-cap check
any future "the plan's number isn't what shipped" deviation deserves: don't just confirm the stated
new ceiling isn't exceeded, confirm the *old* ceiling is actually passed through.

See also `[[project_hq_chart_layers_stage3_4_sheetstore_lock_verified_by_stress]]` (the
`CalibrationStore` stress test here used the same shape, found zero errors, lock design holds);
`[[feedback_untested_branch_correct_but_uncovered_is_still_a_required_fix]]` (Required Fix 1,
re-confirmed resolved and still passing in this tree — `158a0f43` is an ancestor of `91365336`).

**One required fix, cheap**: `server.py`'s `_read_json_body` docstring still names the fixed
`BODY_MAX_BYTES` even though this diff gave the method a `max_bytes` parameter other routes now
override — the Implementer changed the method's own signature and left the docstring describing
the old, non-parameterised behaviour. Worth watching for on any future method that gains a
parameter without its docstring being re-read for "still literally true."
