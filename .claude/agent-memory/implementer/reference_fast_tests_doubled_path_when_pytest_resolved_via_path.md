---
name: reference_fast_tests_doubled_path_when_pytest_resolved_via_path
description: .claude/scripts/fast-tests.sh mis-resolves pytest's path when $SUB/.venv is missing (fresh worktree) and PATH is pre-populated with another venv's bin dir -- known, not fixed
type: reference
---

In a fresh agent worktree for `raster-chart-viewer` (no `.venv` there -- gitignored, per
`feedback_worktree_no_venv.md`/`feedback_worktree_missing_venv.md`), running
`.claude/scripts/fast-tests.sh raster-chart-viewer` with the main checkout's venv `bin/` prepended
to `PATH` fails at the smoke step with no useful error (`fast-tests: raster-chart-viewer smoke
FAILED -- collection error`), even though running the exact command it prints
(`PYTHONPATH=src .venv/bin/pytest tests -q --collect-only`) by hand, substituting the real absolute
pytest path, collects cleanly.

**Root cause, read from the script (`.claude/scripts/fast-tests.sh` lines ~40-46):**
```sh
PYTEST="$SUB/.venv/bin/pytest"
[ -x "$PYTEST" ] || PYTEST=$(command -v pytest || true)
...
(cd "$SUB" && PYTHONPATH="$PP" "$ROOT/$PYTEST" tests -q --collect-only ...)
```
When `$SUB/.venv/bin/pytest` doesn't exist, it falls back to `command -v pytest`, which (with the
main checkout's venv on `PATH`) resolves to an *absolute* path
(`/home/sg/Code/.../raster-chart-viewer/.venv/bin/pytest`). The later invocation unconditionally
prepends `$ROOT/`, producing a doubled, nonexistent path
(`$ROOT//home/sg/Code/.../raster-chart-viewer/.venv/bin/pytest`), which fails silently under the
`>/dev/null 2>&1` redirect in the smoke step.

**Not a bug in the subproject or the feature being implemented** -- confirmed by running the
equivalent command directly with the real absolute path, which works. Not fixed as part of an
unrelated feature (out of scope); just run the Python checks directly instead when this happens:
```sh
cd <subproject> && PYTHONPATH=src /path/to/main/checkout/<subproject>/.venv/bin/pytest tests -q
```
Flag it in the implementation report rather than silently working around it, so DoD or whoever
touches this script next has the repro.
