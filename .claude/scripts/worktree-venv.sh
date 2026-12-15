#!/usr/bin/env bash
# worktree-venv.sh -- give a worktree working subproject venvs, for checks, tests and running.
#
#   .claude/scripts/worktree-venv.sh                 # link every subproject the main checkout has a venv for
#   .claude/scripts/worktree-venv.sh body-layer ...  # only these
#   .claude/scripts/worktree-venv.sh --fresh <sub>   # build a real venv here instead (branch changed deps)
#   .claude/scripts/worktree-venv.sh --status        # show what each subproject resolves to
#
# Run from inside the worktree. A worktree starts without any .venv (git-ignored), so
# `<sub>/.venv/bin/...` and every run-script fails there.
#
# Default is a SYMLINK to the main checkout's venv. That is correct here, not a shortcut: no
# subproject is pip-installed into its venv (no editable .pth, checked 2026-12-12); code is loaded
# by `PYTHONPATH=src` relative to the CWD, so a linked venv runs the WORKTREE's code. What it shares
# is the installed dependencies -- a `pip install` through the link changes the main checkout's venv
# too. If the branch needs different dependencies, use --fresh for that subproject.
#
# The subproject .gitignore says `.venv/`, which matches directories only; a symlink named .venv
# would show as untracked and could be committed. So this adds `/<sub>/.venv` to the repo's shared
# info/exclude (one file for all worktrees, never tracked) before linking.
set -uo pipefail

TOP=$(git rev-parse --show-toplevel 2>/dev/null) || { echo "not in a git tree" >&2; exit 2; }
COMMON=$(cd "$(git rev-parse --git-common-dir)" && pwd)
MAIN=$(cd "$COMMON/.." && pwd)
EXCLUDE="$COMMON/info/exclude"
cd "$TOP" || exit 2

subs_all() { "$TOP/.claude/scripts/subprojects.sh" --code; }

exclude_line() {
    local line="/$1/.venv"
    mkdir -p "$(dirname "$EXCLUDE")"
    grep -qxF "$line" "$EXCLUDE" 2>/dev/null || printf '%s\n' "$line" >>"$EXCLUDE"
}

status() {
    for s in $(subs_all); do
        if [ -L "$s/.venv" ]; then echo "$s: linked -> $(readlink "$s/.venv")"
        elif [ -x "$s/.venv/bin/python" ]; then echo "$s: own venv"
        elif [ -x "$MAIN/$s/.venv/bin/python" ]; then echo "$s: none (main has one; run this script)"
        else echo "$s: none (main has none either)"; fi
    done
}

if [ "${1:-}" = "--status" ]; then status; exit 0; fi

if [ "$TOP" = "$MAIN" ]; then
    echo "this is the main checkout, not a worktree; nothing to do" >&2
    exit 0
fi

if [ "${1:-}" = "--fresh" ]; then
    s=${2:-}
    [ -n "$s" ] && [ -f "$s/pyproject.toml" ] || { echo "usage: --fresh <subproject with pyproject.toml>" >&2; exit 2; }
    [ -L "$s/.venv" ] && rm "$s/.venv"
    [ -e "$s/.venv" ] && { echo "$s/.venv already exists as a real venv; remove it yourself to rebuild" >&2; exit 1; }
    PY=$("$MAIN/$s/.venv/bin/python" -c 'import sys; print(sys.executable)' 2>/dev/null || command -v python3)
    exclude_line "$s"
    echo "$s: building fresh venv with $PY"
    "$PY" -m venv "$s/.venv" && (cd "$s" && .venv/bin/pip install -q -e '.[dev]') || { echo "$s: build FAILED" >&2; exit 1; }
    status | grep "^$s:"
    exit 0
fi

SUBS=${*:-$(subs_all)}
for s in $SUBS; do
    [ -d "$s" ] || { echo "$s: no such directory" >&2; continue; }
    if [ -L "$s/.venv" ] || [ -e "$s/.venv" ]; then echo "$s: already has .venv, left alone"; continue; fi
    if [ ! -x "$MAIN/$s/.venv/bin/python" ]; then echo "$s: main checkout has no venv, skipped"; continue; fi
    exclude_line "$s"
    ln -s "$MAIN/$s/.venv" "$s/.venv" && echo "$s: linked"
done
