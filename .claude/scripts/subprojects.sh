#!/bin/bash
# The one answer to "which subprojects are there" -- derived from tracked files, never from a list.
#
# Usage:
#   .claude/scripts/subprojects.sh            # same as --code
#   .claude/scripts/subprojects.sh --code     # subprojects with code to check (own pyproject.toml)
#   .claude/scripts/subprojects.sh --roadmaps # subprojects with their own ROADMAP/ directory
#
# One directory name per line, sorted. Run from anywhere inside the repo or a worktree of it.
#
# Why this exists (2026-12-02 integrity audit, Tier 1 #5): root CLAUDE.md named two sources as
# "equivalent" -- root ROADMAP.md's status table and `git ls-files '*/pyproject.toml'` -- and they
# came apart in both directions. launcher has code but, by user direction, no roadmap (X-B40);
# wingbrain has a roadmap but no code. Anyone taking the check list from the table never ran
# launcher's checks. Two questions, two derived answers:
#
#   --code      "what do I run ruff/mypy/pytest in?"  -> tracked <dir>/pyproject.toml
#   --roadmaps  "where does milestone status live?"   -> tracked <dir>/ROADMAP/*
#
# Both read `git ls-files`, so a new subproject appears the moment its first file is committed,
# and nothing written in prose can drift from it. The status table is a *view* of --roadmaps,
# never a source.
set -euo pipefail

mode="${1:---code}"
cd "$(git rev-parse --show-toplevel)"

case "$mode" in
    --code)
        git ls-files '*/pyproject.toml' | awk -F/ 'NF==2 {print $1}' | sort -u
        ;;
    --roadmaps)
        git ls-files '*/ROADMAP/*' | awk -F/ 'NF==3 {print $1}' | sort -u
        ;;
    -h|--help)
        sed -n '2,9p' "$0" | sed 's/^# \{0,1\}//'
        ;;
    *)
        echo "subprojects.sh: unknown option '$mode' (use --code or --roadmaps)" >&2
        exit 2
        ;;
esac
