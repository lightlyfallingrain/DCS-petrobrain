---
name: fast-tests-sh-broken-shebang-wsl
description: .claude/scripts/fast-tests.sh calls $SUB/.venv/bin/pytest directly, which fails with a broken-shebang error in this WSL clone whenever that venv was built on another machine (borrowed or symlinked in) -- pre-existing, not caused by any one change
metadata:
  type: feedback
---

`.claude/scripts/fast-tests.sh <subproject>` resolves `$SUB/.venv/bin/pytest` and invokes it
directly (not via `python -m pytest`). In this WSL clone, any `.venv` built elsewhere (the main
checkout's own venvs, per the auto-memory note "WSL venv broken shebangs — use
`.venv/bin/python -m <tool>`") has a shebang line that does not resolve here, so direct invocation
fails with `.venv/bin/pytest: cannot execute: required file not found` at the smoke-test step,
before any test runs.

**Confirmed pre-existing, not introduced by any change**: `cd /home/sg/Code/DCS-petrobrain &&
.claude/scripts/fast-tests.sh world-model` fails identically on the **unmodified main checkout**.
A venv created fresh *in this WSL environment* (e.g. `python3 -m venv dcs-coords/.venv`) does not
have this problem — `fast-tests.sh dcs-coords` ran clean.

**How to apply**: when `fast-tests.sh <subproject>` fails at the smoke step with this exact
"required file not found" error, don't treat it as a regression in the change under test. Run the
equivalent checks manually instead — `<venv>/bin/python -m ruff format --check`,
`-m ruff check`, `-m mypy src` (from inside the subproject), `-m pytest tests -q` with the right
`PYTHONPATH` — borrowing the main checkout's venv binaries by absolute path
(`[[worktree-without-venv-borrow-tooling]]`, `[[worktree-venv-borrow-also-applies-to-implementer]]`),
which works fine since `python -m <tool>` doesn't go through the broken shebang. Report what was
actually run instead of silently skipping verification.

**Do not "fix" this by symlinking `$SUB/.venv` into the worktree and leaving it** — a symlinked
`.venv` is not matched by a trailing-slash `.venv/` gitignore pattern the way a real directory is
(`git check-ignore -v` confirms), so it shows up as untracked and must be removed again before the
worktree's `git status` is clean. A temporary symlink to prove the point (then removed) is fine;
a permanent one is not.
