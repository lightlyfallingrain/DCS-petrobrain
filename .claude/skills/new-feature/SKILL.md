---
name: new-feature
description: Start isolated work from the experimental integration branch.
---

1. Inspect priority, existing branches/worktrees and related plans.
2. Create a named feature worktree from local `experiment/lean-agents`:
   `git worktree add -b feature/<name> ../<repo>-<name> experiment/lean-agents`
3. Check out only in the new worktree; preserve the user's root.
4. Run `.claude/scripts/worktree-venv.sh` within it as needed. Use a fresh venv if dependencies change.
5. Follow the workflow in AGENTS.md; keep the exact tip SHA in agent briefs.

Never branch the experimental workflow from main or merge into main.
