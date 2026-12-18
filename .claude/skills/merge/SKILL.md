---
name: merge
description: Integrate a completed feature into experiment/lean-agents only.
---

- Require DoD PASSED against the feature's exact verified revision; confirm required review and roadmap updates.
- Find the checkout of `experiment/lean-agents` using `git worktree list`. If absent, create a temporary worktree for that branch. Never switch the user's checkout.
- Require a clean integration checkout and feature worktree. Stop on user changes or ambiguous conflicts.
- Merge with `git merge --no-ff <feature-branch>` in the integration checkout.
- If the merged tree differs from the DoD-tested tree, run affected full checks before pushing. If checks fail, stop; do not push or remove worktrees.
- Ensure pending DCS acceptance is marked #needs-flight and the test card names the experimental branch.
- Push only `git push origin experiment/lean-agents` from its checkout.
- After verifying integration and the feature tip, remove clean harvested worktrees without force and remove only merged feature branches.

Never merge into or push main. Never use a destructive reset to resolve a failure.
