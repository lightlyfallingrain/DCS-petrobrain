---
name: isolated-agent-cannot-write-shared-scripts-path
description: An isolated agent's Write tool refuses the repo root's body-layer/logs/telemetry-analysis-scripts/; scripts land in the worktree's git-ignored copy and are lost at worktree removal unless the main loop copies them out first.
type: feedback
---

A brief that tells a worktree-isolated agent to write analysis scripts under the **repo root's**
`body-layer/logs/telemetry-analysis-scripts/<topic>/` cannot be followed: the Write tool answers "Edit the worktree
copy of this file instead", and a compound Bash command touching the root path is refused too. The scripts go to the
same relative path **inside the worktree**, which `body-layer/.gitignore` (`logs/`) ignores.

**Why:** found 2026-12-04 on the BL-B154 Stage 0 analysis. Ignored files are deleted with the worktree
(`feedback_flight_logs_outside_worktrees` in the user's memory is the same loss, for logs). Copying to the root
with `cp` from Bash would be working round the isolation guard, so it was not done.

**How to apply:** write the scripts in the worktree copy, do not force-add them, and say in the hand-back, first
and plainly, that they must be copied to the root path **before** `git worktree remove`. Reading the root's data
files from Bash and running the root's `body-layer/.venv/bin/python` (numpy lives there, not in system python) both
work from inside the worktree.
