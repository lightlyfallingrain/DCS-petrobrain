# Trying the lean profile

The experiment is isolated from main. From your normal checkout, run:

```sh
git fetch origin
git worktree add -b experiment/lean-agents ../DCS-petrobrain-lean origin/experiment/lean-agents
cd ../DCS-petrobrain-lean
claude
```

If the branch already exists locally, use `git worktree add ../DCS-petrobrain-lean experiment/lean-agents` instead. If it is already checked out elsewhere, use that existing worktree. Do not force or reset it.

Check `/agents` and `/hooks` in Claude Code; the eight project roles should be available. The project worktree setting starts agents from the session HEAD. The orchestrator still names the intended feature SHA, and agents verify it before work. Use an orchestrator session in the feature worktree when the integration HEAD is not an ancestor of the feature revision.

Try one bounded backlog item; observe actual tool/agent use, report sizes, verification and integration. Normal flight observations are triaged separately. Use the root instructions and active plans, not historical prose. Do not install or replace shared git hooks just to try the experiment.

To stop experimenting, leave this worktree and return to the original checkout. No merge to main is implicit.
