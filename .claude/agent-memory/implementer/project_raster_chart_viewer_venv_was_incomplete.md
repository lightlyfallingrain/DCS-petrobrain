---
name: project_raster_chart_viewer_venv_was_incomplete
description: raster-chart-viewer's main-checkout .venv (as of 2026-12-08) had only pillow+pip installed -- ruff/mypy/pytest were missing entirely, unlike the worktree-has-no-venv-at-all situation other memories cover. Check before assuming checks can run.
metadata:
  type: project
---

On RC-2 (2026-12-08), `/home/sg/Code/DCS-petrobrain/raster-chart-viewer/.venv` -- the **main
checkout's own** venv, not a worktree copy -- had `pip list` show only `pillow` and `pip`.
`ruff`/`mypy`/`pytest` were not installed at all, so none of `ruff format --check`, `ruff check`,
`mypy src`, `pytest tests -q` could run until they were. This is a different problem from the
worktree-vs-main-checkout venv-sharing issue the other `feedback_worktree_*_venv*` memories cover
(where the *worktree* simply has no `.venv` because it's gitignored and per-clone) -- here the
*main checkout's* shared venv itself was missing tools its own `CLAUDE.md` documents as part of
the standard setup.

**Fixed by installing exactly the pinned versions `raster-chart-viewer/CLAUDE.md`'s own
"reinstall with" command names**: `pip install "pillow>=9.1" "ruff==0.16.6" "mypy==2.3.1"
"pytest==9.1.1"` into that same main-checkout venv. This restores already-declared/documented
dependencies rather than adding new ones, so it did not need the "no new dependency without
permission" escalation.

**Why worth a memory**: this may have been a one-off (an incomplete setup, now fixed by this
install), or it may recur if the venv is ever recreated without the full reinstall command. Either
way, don't assume `raster-chart-viewer/.venv/bin/<tool>` resolving the binary (vs. a bare
`No module named <tool>` from `python -m <tool>`) means the venv is complete -- `pip list` is a
cheap first check if any of the four commands fail with a missing-module error, before escalating
or reporting the checks as blocked.
