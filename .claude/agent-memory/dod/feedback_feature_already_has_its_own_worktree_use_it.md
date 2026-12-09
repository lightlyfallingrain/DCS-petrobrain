---
name: feature-already-has-its-own-worktree-use-it
description: When the dispatched worktree lands on the wrong branch but `git worktree list` shows the feature branch already checked out at the expected tip in its own worktree, do all verification/writing there directly — simpler than checkout/ff-only/archive
metadata:
  type: feedback
---

**Before reaching for `git checkout`, `--ff-only`, or a `git archive` scratch tree
([[feedback_stale_worktree_base_try_plain_checkout_first]]), run `git worktree list` first.** If
the feature branch is already checked out — at exactly the expected tip — in its own worktree
(common in this project: "a feature's own worktree is named after the feature and lives until it
merges," `AGENTS.md`), the dispatched DoD worktree was simply the wrong one to be in. There is
nothing to fast-forward, archive, or check out: just do the DoD work (checks, report, roadmap edit,
commit) directly inside that existing worktree.

**Why:** `mi-brief-comms-format` (2026-12-09) dispatched DoD into
`agent-ab78c270c9f850bd6`/`worktree-agent-ab78c270c9f850bd6`, parked on an unrelated merged branch
(`bba6596e`). `git worktree list` showed `feature/mi-brief-comms-format` already checked out at the
exact expected tip `a9e4a27e` in `/Users/sg/Code/DCS-petrobrain-briefing`. No checkout/merge/archive
was needed or possible (the branch was held there, not free) — the correct move was to `cd` there
and run every check, write `dod-check.md`, edit the roadmap, and commit, all inside that worktree,
leaving the dispatched worktree untouched.

**How to apply**: report the mismatch first (per the stale-base memory), then `git worktree list`
before deciding a remedy. A feature branch "held elsewhere" is not automatically a reason to
`git archive` a snapshot — only reach for that when the holding worktree is *not* already at the
tip you need, or isn't safely usable for some other stated reason. The simplest true fact — "this
branch already has a live, correct worktree; use it" — beats every fallback built for the case
where it doesn't.
