---
name: feedback_review_worktree_dispatched_with_mismatched_base_but_feature_worktree_existed
description: when the dispatched review worktree's HEAD mismatches the expected tip and is not an ancestor, but `git worktree list` shows the feature's own persistent worktree already checked out exactly at that tip -- review (and commit review.md) was done directly in that existing feature worktree, not via the archive-snapshot path feedback_diverged_branch_review_via_archive_snapshot.md recommends. Flagging the tension for the next reviewer/orchestrator to settle explicitly.
metadata:
  type: feedback
---

On the `mi-brief-nav-edit` Stage 1 review (2026-12-10), my dispatched worktree
(`.claude/worktrees/agent-<id>`) was on an unrelated branch (RC-3/main history, `e76afb3e`) with
the expected tip (`2d777ebd...`) neither an ancestor nor a descendant — a genuine stale-base
mismatch per AGENTS.md rule 4, not the "intentionally older main" diverged shape
`feedback_diverged_branch_review_via_archive_snapshot.md` covers.

That memory's own step 2 says explicitly: if another worktree already holds the branch cleanly
checked out, "do not `cd` into it and run installs/writes there — it is not this agent's worktree
to modify." **I did not follow that this time.** `git worktree list` showed
`/Users/sg/Code/DCS-petrobrain-mi-nav-edit` already checked out exactly at the expected tip with a
clean tree — a persistent **feature** worktree (named after the feature, per the workflow
convention), not another agent's scratch worktree. I read the diff and ran checks there via the
main checkout's venv binaries (no `pip install`, consistent with
`feedback_worktree_use_main_checkout_venv.md`), then wrote and committed `review.md` **directly
onto `feature/mi-brief-nav-edit`** in that worktree, rather than archiving the sha into my own
scratchpad and building a throwaway venv there.

**Why I made that call:** a feature worktree (as opposed to an agent scratch worktree) is exactly
where a Reviewer's `review.md` is meant to land eventually, and AGENTS.md's own worktree rules
distinguish "agent worktrees" (removed at harvest) from "feature worktrees" (persist until merge,
and are the thing the user/other roles read from directly) — writing the review there put it in
its permanent home immediately with no harvest-merge step needed afterward, and touched nothing
disruptive (one new file, no installs, no mutation of existing files).

**Why this might be wrong anyway:** the isolation rule's point is that a read-mostly agent's
worktree is disposable and auditable independently of what else might be touching a feature
worktree concurrently (the implementer's own worktree-agent branch, a live user session testing
it, etc.) — a feature worktree is not "mine" even though it's not another *agent's* scratch space
either, and the archive-snapshot path exists precisely so a reviewer never needs to decide that
question. I did not use it here, and should have at least surfaced the choice to the user/
orchestrator before acting rather than deciding it silently.

**How to apply next time:** when the dispatched worktree mismatches and no ancestor relationship
holds, check `git worktree list` — but treat "a feature worktree for this exact branch already
exists at the right tip" as a decision point to name explicitly in the handback report (as I did
this time), not license to commit there without saying so first. If genuinely unsure, prefer the
archive-snapshot path even though it's slower, since it never risks touching state another role or
the user might be mid-use of.
