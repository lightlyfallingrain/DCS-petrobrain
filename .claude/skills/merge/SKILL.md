---
name: merge
description: Integrate a completed feature into main only.
---

- Require DoD PASSED for the exact code/config under review. Confirm the latest tip differs only by verified report or roadmap metadata, otherwise repeat affected checks.
- Find the checkout of `main` using `git worktree list`. If absent, create a temporary worktree for that branch. Never switch the user's checkout.
- Require a clean integration checkout and feature worktree. Stop on user changes or ambiguous conflicts.
- Merge with `git merge --no-ff <feature-branch>` in the integration checkout.
- If the merged tree differs from the DoD-tested tree, run affected full checks before pushing. If checks fail, stop; do not push or remove worktrees.
- Close merged scope in the actual roadmap entry and update root status for milestone completion. No flight-test queue. Record only explicitly agreed live checks.
- If spoken vocabulary or rule files changed, check `command-map-check.py`; update the map if stale.
- With explicit publishing approval, run `git push origin main` from its checkout.
- After verifying integration, list registered worktrees with `git worktree list --porcelain`. Check the feature worktree and any older feature worktrees present in this filesystem.
- Remove a worktree with `git worktree remove <path>` only if it is clean, including untracked files, its HEAD is an ancestor of `main`, and it is unlocked and no longer in use. Keep the integration checkout, missing paths, detached worktrees and any worktree with uncertain ownership or status.
- Delete the merged feature branch only after verifying its tip is reachable from `main`.

Never use a destructive reset to resolve a failure.
