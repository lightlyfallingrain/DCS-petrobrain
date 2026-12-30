# Post-merge worktree cleanup

- Role — independent DoD, Codex light workflow
- Reviewed revision — `7b1f47fbc227a21cc3609388455c46a07419f4bd`
- Verdict — PASSED

The merge skill now checks registered local feature worktrees after verifying integration. Removal requires a clean checkout, including untracked files, ancestry in main, an unlocked worktree and confirmed disuse. The instructions preserve the integration checkout, missing paths, detached worktrees and uncertain ownership or status. Branch deletion is limited to the merged feature branch after checking its tip.

Verified the single-file diff with `git diff --check`, the Codex workflow's merge skill reference, and the linked skill's canonical content. Read the actual worktree inventory and checked Git ancestry for the three integrated tips and the unmerged firing-event tip. This was a read-only check of the cleanup logic. No real worktrees were removed in this review. No executable code, subproject checks or roadmap milestone apply.

Ready for local integration.
