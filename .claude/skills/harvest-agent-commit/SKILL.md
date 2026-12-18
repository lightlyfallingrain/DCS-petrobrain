---
name: harvest-agent-commit
description: Safely transfer an isolated agent's committed output to its feature branch.
---

- Require agent's reported commit SHA, changed paths and clean status.
- Locate its worktree and inspect actual tip, diff and commits. Verify the SHA and expected input revision.
- Ensure feature worktree is clean. Fast-forward if possible; otherwise cherry-pick only the intended commits. Stop on ambiguity or conflicts.
- Verify the result against the complete changed-path list, including reports or research.
- Remove the agent worktree only after verifying all intended changes were captured. Never use force.
- Recheck agent branch tip before deleting it. If it moved, inspect and harvest the additional changes first.
