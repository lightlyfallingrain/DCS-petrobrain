---
name: merge
description: Integrate a completed feature into experiment/lean-agents only.
---

- Require DoD PASSED for the exact code/config under review. Confirm the latest tip differs only by verified report or roadmap metadata, otherwise repeat affected checks.
- Find the checkout of `experiment/lean-agents` using `git worktree list`. If absent, create a temporary worktree for that branch. Never switch the user's checkout.
- Require a clean integration checkout and feature worktree. Stop on user changes or ambiguous conflicts.
- Merge with `git merge --no-ff <feature-branch>` in the integration checkout.
- If the merged tree differs from the DoD-tested tree, run affected full checks before pushing. If checks fail, stop; do not push or remove worktrees.
- Close merged scope in the actual roadmap entry and update root status for milestone completion. No flight-test queue. Record only explicitly agreed live checks.
- If spoken vocabulary or rule files changed, check `command-map-check.py`; update the map if stale.
- Push only `git push origin experiment/lean-agents` from its checkout.
- After verifying integration and the feature tip, remove clean harvested worktrees without force and remove only merged feature branches.

Never merge into or push main. Never use a destructive reset to resolve a failure.
