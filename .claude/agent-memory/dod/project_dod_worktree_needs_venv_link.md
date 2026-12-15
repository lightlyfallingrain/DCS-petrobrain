---
name: dod-worktree-needs-venv-link
description: a DoD worktree starts with no .venv at all (git-ignored) -- run .claude/scripts/worktree-venv.sh <subproject> before any ruff/mypy/pytest call, or every check tool reports "no such file or directory"
metadata:
  type: project
---

On BL-B123, this DoD pass's own worktree (`.claude/worktrees/agent-a96882362ed30d9d8`) had no
`body-layer/.venv` at all — `body-layer/.venv/bin/ruff`, `.venv/bin/mypy`, `.venv/bin/pytest` all
failed with a plain "no such file or directory", which reads exactly like a missing dependency or
a broken venv, not like "this worktree was never linked."

**Why:** `.venv/` is gitignored per subproject, so every fresh worktree (agent worktrees included,
not just feature worktrees) starts with none. `.claude/scripts/worktree-venv.sh <subproject>`
symlinks the main checkout's venv in — it is a no-op if the subproject already has one, and prints
`<sub>: linked` on success. It is not run automatically for an agent-isolation worktree; only some
`new-feature`-created worktrees get it at creation time (commit `9119a4c2`).

**How to apply:** before running any subproject's format/lint/type/test commands from inside an
isolated worktree (DoD, Reviewer, Security, Performance Reviewer, Architect — any role dispatched
with `isolation: "worktree"`), run `.claude/scripts/worktree-venv.sh <subproject>` first if the
venv call fails with "no such file or directory." Don't mistake the failure for a real dependency
problem — check `ls <subproject>/.venv` before concluding anything is actually broken.

See [[fast-tests-mislabeled-as-full-suite]] (reviewer memory) for a different BL-B123 DoD-adjacent
finding on the same branch.
