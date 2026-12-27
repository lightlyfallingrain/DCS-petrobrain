#!/bin/bash
# Hook script: PostToolUse on Edit|Write for a .py file. Runs mypy for whichever
# subproject the edited file belongs to.
#
# SUBPROJECTS ARE DISCOVERED, NOT ENUMERATED: a hardcoded list silently gives a
# new subproject no post-edit type signal.
#
# Two more requirements, shared with commit-quality-gate.sh:
#   - Bare `mypy` is not on PATH; each subproject keeps its own .venv, so the
#     venv binary is resolved, like dod-check does.
#   - mypy's config discovery is CWD-only, so it must be invoked from inside the
#     subproject or it loses `strict` and the CWD-relative `mypy_path`, reporting
#     phantom import errors.
#
# COST: measured ~110 ms for the whole of body-layer's src with a warm
# .mypy_cache, the same as for a single file -- mypy's incremental cache, not the
# file count, sets the price. So the whole-src check is kept: it catches breakage
# in files that import the edited one, which a single-file check would miss.
set -uo pipefail
cd "$CLAUDE_PROJECT_DIR" || exit 0

FILE_PATH=$(jq -r '.file_path // empty')
[ -z "$FILE_PATH" ] && exit 0

# Normalize to a path relative to the repo root, if it isn't already.
case "$FILE_PATH" in
    "$CLAUDE_PROJECT_DIR"/*) FILE_PATH="${FILE_PATH#"$CLAUDE_PROJECT_DIR"/}" ;;
esac

# Which subproject does the edited file belong to? Only ones with src/ count.
SUB=${FILE_PATH%%/*}
[ "$SUB" = "$FILE_PATH" ] && exit 0          # file at repo root, no subproject
[ -d "$SUB/src" ] || exit 0                  # not a checkable subproject

# Only type-check edits to the subproject's own source tree.
case "$FILE_PATH" in
    "$SUB"/src/*|"$SUB"/tests/*) ;;
    *) exit 0 ;;
esac

if [ -x "$SUB/.venv/bin/mypy" ]; then
    MYPY="$PWD/$SUB/.venv/bin/mypy"
elif command -v mypy >/dev/null 2>&1; then
    MYPY=mypy
else
    exit 0                                    # no toolchain: stay silent, the commit gate reports it
fi

(cd "$SUB" && "$MYPY" src) 2>&1 | tail -30
exit 0
