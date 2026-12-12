#!/usr/bin/env bash
# subproject-checks.sh -- one command for a subproject's format/lint/type/test sequence, runnable
# from the repo root OR any worktree.
#
#   .claude/scripts/subproject-checks.sh <subproject> [--verify] [changed-path ...]
#
# Default mode formats (ruff format writes). --verify is read-only (ruff format --check), for an
# intake check of work someone else committed. Tests are the fast set (fast-tests.sh).
#
# Why it exists: feature worktrees carry no .venv (it is git-ignored), so `<sub>/.venv/bin/<tool>`
# does not resolve there, and the subproject CLAUDE.md "Commands" blocks use bare `ruff`/`pytest`,
# which are not on PATH. A small model handed those commands fails on them before it reaches the
# code (opencode-handoff skill). This resolves the venv from the worktree first, then from the
# main checkout via `git rev-parse --git-common-dir` -- no absolute path, so nothing personal is
# written into a tracked file -- puts it first on PATH, and delegates tests to fast-tests.sh.
set -uo pipefail

SUB=${1:-}
[ -n "$SUB" ] || { echo "usage: subproject-checks.sh <subproject> [--verify] [changed-path ...]" >&2; exit 2; }
shift
VERIFY=0
if [ "${1:-}" = "--verify" ]; then VERIFY=1; shift; fi

TOP=$(git rev-parse --show-toplevel 2>/dev/null) || { echo "not in a git tree" >&2; exit 2; }
cd "$TOP" || exit 2
[ -d "$SUB/src" ] || { echo "no such subproject with src/: $SUB" >&2; exit 2; }

MAIN=$(cd "$(git rev-parse --git-common-dir)/.." && pwd)
VENV=""
for cand in "$TOP/$SUB/.venv" "$MAIN/$SUB/.venv"; do
    if [ -x "$cand/bin/python" ]; then VENV="$cand"; break; fi
done
[ -n "$VENV" ] || { echo "no .venv for $SUB in this worktree or the main checkout" >&2; exit 2; }
export PATH="$VENV/bin:$PATH"

TARGETS="$SUB/src"
[ -d "$SUB/tests" ] && TARGETS="$TARGETS $SUB/tests"

fail=0
step() { echo "== $1"; shift; "$@" || { echo "FAILED: $*"; fail=1; }; }

if [ "$VERIFY" = 1 ]; then
    # shellcheck disable=SC2086
    step "format (check)" ruff format --check $TARGETS
else
    # shellcheck disable=SC2086
    step "format" ruff format $TARGETS
fi
# shellcheck disable=SC2086
step "lint" ruff check $TARGETS
step "types" sh -c "cd '$SUB' && mypy src"
if [ -d "$SUB/tests" ]; then
    step "tests (fast set)" "$TOP/.claude/scripts/fast-tests.sh" "$SUB" "$@"
fi

if [ "$fail" = 0 ]; then echo "ALL CHECKS PASSED ($SUB)"; else echo "CHECKS FAILED ($SUB)"; fi
exit "$fail"
