#!/bin/bash
# Hook script: PreToolUse gate on Write/Edit. Agent memory must live under
# <repo root>/.claude/agent-memory/ -- never at a subproject-relative path like
# body-layer/.claude/agent-memory/. That is a recurring mistake class, also
# caught at commit time by commit-quality-gate.sh; this hook catches it before
# any work is written to the wrong place rather than after a commit fails.
#
# THREE ROOTS ARE VALID: the main checkout, the
# <project>/.claude/worktrees/<name>/ layout, and ANY worktree
# `git worktree list` reports (including the ../<repo-name>-<name> siblings the
# skills prescribe). An isolated agent's repo root is its worktree, and its
# memory belongs there; denying that leaves it no correct move.
#
# PATHS ARE RESOLVED BEFORE COMPARING, so
# <project>/.claude/agent-memory/../../../../tmp/x.md cannot pass on its string
# prefix. The gate is a lint for a recurring mistake rather than the real write
# boundary -- Claude Code's own Write/Edit permissions are that -- but a check
# whose implicit promise ("memory writes stay under .claude/agent-memory/") is
# false for any path containing `..` is worse than no check.
set -uo pipefail

input=$(cat)
file_path=$(printf '%s' "$input" | jq -r '.tool_input.file_path // empty')

[ -z "$file_path" ] && exit 0

case "$file_path" in
  */.claude/agent-memory/*) ;;
  *) exit 0 ;;
esac

root="$CLAUDE_PROJECT_DIR/.claude/agent-memory/"

# Normalize `..`, `.` and doubled slashes before any prefix comparison.
# Done in pure bash rather than with realpath: BSD/macOS realpath has no `-m`,
# and these writes usually create the file, so plain realpath would fail. No
# subprocess also keeps this hook in its ~18 ms band; it runs on every
# Write/Edit.
normpath() {
    local path="$1" out=() seg
    local IFS=/
    for seg in $path; do
        case "$seg" in
            ''|.) ;;
            ..) [ ${#out[@]} -gt 0 ] && unset 'out[${#out[@]}-1]' ;;
            *) out+=("$seg") ;;
        esac
    done
    case "$path" in
        /*) printf '/%s' "${out[*]}" ;;
        *)  printf '%s' "${out[*]}" ;;
    esac
}

resolved=$(normpath "$file_path")
resolved_root="$(normpath "$root")/"

# Valid: the main checkout's own agent-memory directory.
case "$resolved" in
  "$resolved_root"*) exit 0 ;;
esac

# Valid: an agent worktree's agent-memory directory. The path must be
# <project>/.claude/worktrees/<one segment>/.claude/agent-memory/..., which is
# narrow enough that a subproject path cannot satisfy it.
wt_prefix="$CLAUDE_PROJECT_DIR/.claude/worktrees/"
resolved_wt_prefix="$(normpath "$wt_prefix")/"
case "$resolved" in
  "$resolved_wt_prefix"*)
    rest=${resolved#"$resolved_wt_prefix"}
    wt_name=${rest%%/*}
    tail=${rest#"$wt_name"/}
    case "$tail" in
      .claude/agent-memory/*)
        [ -n "$wt_name" ] && case "$wt_name" in */*) ;; *) exit 0 ;; esac
        ;;
    esac
    ;;
esac

# Valid: ANY worktree git itself reports. Git is the only thing that actually
# knows where the worktrees are, so this cannot go stale when the naming
# convention changes, as a further hardcoded prefix would.
#
# IT RUNS LAST, deliberately: every cheap test is above (a path not under
# .claude/agent-memory/ returned at the top; both hardcoded roots are pure
# string comparisons), so the subprocess cost lands only on a path that looks
# like agent memory and matched neither. Measured, 20 calls each:
#
#   unrelated file (returns at the top)           ~9 ms
#   main checkout memory write (string compare)   ~10 ms
#   sibling worktree / deny (reaches git)         ~27-30 ms
#
# A subproject path like body-layer/.claude/agent-memory/ is not a registered
# worktree and still denies.
if command -v git >/dev/null 2>&1; then
    # --porcelain, so a worktree path containing spaces survives (plain `worktree
    # list` pads the path with branch/sha columns).
    while IFS= read -r wt; do
        [ -n "$wt" ] || continue
        wt_mem="$(normpath "$wt")/.claude/agent-memory/"
        case "$resolved" in
          "$wt_mem"*) exit 0 ;;
        esac
    done < <(git -C "$CLAUDE_PROJECT_DIR" worktree list --porcelain 2>/dev/null | sed -n 's/^worktree //p')
fi

reason=$(printf 'Agent memory must live at <repo root>/.claude/agent-memory/<role>/. Valid roots are the main checkout (%s), any worktree `git worktree list` reports (including the ../<repo-name>-<name> siblings that .claude/skills/merge/SKILL.md prescribes), and %s<name>/. Wrong path: %s -- this looks like a subproject-relative path, which is the recurring mistake this gate exists to catch. If this IS a worktree, check it is registered: `git worktree list`.' "$root" "$wt_prefix" "$file_path")
printf '{"hookSpecificOutput":{"hookEventName":"PreToolUse","permissionDecision":"deny","permissionDecisionReason":%s}}' "$(printf '%s' "$reason" | jq -Rs .)"
