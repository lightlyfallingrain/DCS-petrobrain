#!/usr/bin/env bash
# PreToolUse on Agent: the second half of the flight-feedback gate.
#
# flight-feedback-gate.sh (UserPromptSubmit) recognises a sortie's observations
# arriving and sets a marker. This fires at the moment the step would actually
# be skipped -- dispatching a planning or building role while that marker is
# still up means going from raw feedback straight to a plan, which is precisely
# what the user asked to stop:
#
#   "Often when I provide feedback or observations from flight, we jump straight
#    into fixing them. That's actually not a very good strategy."
#
# Two hooks rather than one because the first is a reminder at a moment when
# nothing is being decided yet, and reminders at calm moments are the kind that
# get read and then not acted on three turns later. This one lands on the
# action.
#
# NOT A BLOCK. The user may well say "just fix it" -- that is their call to
# make, and this script has no business refusing. It states what is owed and
# lets the dispatch proceed.

set -euo pipefail

PROJECT_DIR="${CLAUDE_PROJECT_DIR:-$(pwd)}"
MARKER="$PROJECT_DIR/.claude/state/flight-feedback-pending"
[ -f "$MARKER" ] || exit 0

input=$(cat)
subagent=$(printf '%s' "$input" | jq -r '.tool_input.subagent_type // empty' 2>/dev/null || true)

case "$subagent" in
  architect|implementer) ;;
  *) exit 0 ;;
esac

since=$(cat "$MARKER" 2>/dev/null || echo "earlier")

jq -n '{hookSpecificOutput:{hookEventName:"PreToolUse",additionalContext:"Flight feedback remains uncaptured. Capture it and explore ambiguous behaviour before proceeding. This is advisory; respect explicit user direction."}}'
