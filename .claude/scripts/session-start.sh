#!/bin/bash

INPUT=$(cat 2>/dev/null || true)
SESSION_ID=$(printf '%s' "$INPUT" | jq -r '.session_id // empty' 2>/dev/null || true)

if [ -n "$SESSION_ID" ]; then
    MARKER_KEY="$SESSION_ID"
else
    MARKER_KEY="ppid-${PPID}"
fi

STATE_DIR="${CLAUDE_PROJECT_DIR:-.}/.claude/state/sessions"
mkdir -p "$STATE_DIR" 2>/dev/null || true
SESSION_MARKER="$STATE_DIR/$MARKER_KEY"

find "$STATE_DIR" -type f -mmin +720 -delete 2>/dev/null || true

[ -f "$SESSION_MARKER" ] && exit 0   # already greeted this context, stay silent

touch "$SESSION_MARKER"
jq -n '{hookSpecificOutput:{hookEventName:"UserPromptSubmit",additionalContext:"Check current roadmap priorities, existing branches/worktrees and relevant plans before starting. Follow AGENTS.md. Experimental integration baseline: experiment/lean-agents."}}'
