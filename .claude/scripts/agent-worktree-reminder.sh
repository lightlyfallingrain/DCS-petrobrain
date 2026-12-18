#!/usr/bin/env bash
# Dispatch reminder; independent SHA existence checks are in agent-sha-gate.sh.
set -euo pipefail
input=$(cat)
role=$(printf '%s' "$input" | jq -r '.tool_input.subagent_type // empty')
case "$role" in
    architect|implementer|reviewer|debugger|dod|performance-security|investigator|goal-aligner) ;;
    *) exit 0 ;;
esac
jq -n '{hookSpecificOutput:{hookEventName:"PreToolUse",additionalContext:"Use isolation: worktree. Brief must name target branch, expected HEAD SHA and input documents. Check HEAD first; fast-forward only a clean ancestor, otherwise stop. Never reset onto another revision. Commit outputs, report actual SHA and changed paths for harvest."}}'
