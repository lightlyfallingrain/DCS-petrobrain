---
name: new-feature
description: Start isolated work from main.
---

1. Inspect priority, existing branches/worktrees and related plans.
2. Create a named feature worktree from local `main`:
   `git worktree add -b feature/<name> ../<repo>-<name> main`
3. Check out only in the new worktree; preserve the user's root.
4. Run `.claude/scripts/worktree-venv.sh` within it as needed. Use a fresh venv if dependencies change.
5. Follow the workflow in AGENTS.md; keep the exact tip SHA in agent briefs.
