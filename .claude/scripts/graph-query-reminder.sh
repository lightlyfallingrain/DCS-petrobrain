#!/usr/bin/env bash
# PreToolUse on Agent: remind the three recon-shaped roles to query the
# knowledge graph before concluding that something is undocumented.
#
# Why a hook and not a sentence in CLAUDE.md: "before concluding" names an
# internal state nothing can observe, so a written rule is never caught
# failing, and in practice it is not followed. A rule that must be remembered
# at the exact moment attention is elsewhere will keep being broken.
#
# Dispatching one of these three roles IS observable, and it is the moment
# prior documentation matters most -- e.g. an earlier debug pass on the
# identical mechanism, with a shipped partial fix, is one graph query away.
#
# Advisory only: it injects context and always exits 0. It must never block a
# dispatch, because the graph being stale or absent is not a reason to stop work.
set -euo pipefail

input=$(cat)
role=$(echo "$input" | jq -r '.tool_input.subagent_type // empty' 2>/dev/null || true)

case "$role" in
    architect|debugger|investigator|goal-aligner) ;;
    *) exit 0 ;;
esac

PROJECT_DIR="${CLAUDE_PROJECT_DIR:-.}"
[ -d "$PROJECT_DIR/graphify-out" ] || exit 0

staleness=""
report="$PROJECT_DIR/graphify-out/GRAPH_REPORT.md"
if [ -f "$report" ]; then
    built=$(date -r "$report" "+%Y-%m-%d %H:%M" 2>/dev/null || echo unknown)
    staleness=" The semantic layer was last built $built -- anything written since is not in it, so treat a miss as 'not indexed yet', never as 'does not exist'."
fi

jq -n --arg role "$role" --arg stale "$staleness" '{
  hookSpecificOutput: {
    hookEventName: "PreToolUse",
    additionalContext: ("GRAPH QUERY OWED (\($role) dispatch): before this agent concludes that anything is undocumented, unplanned, or not yet decided, it must query the knowledge graph -- `.claude/scripts/gq.sh \"<question>\"`, which ends its answer with the source files to read. Use `graphify path \"<A>\" \"<B>\"` for how two concepts connect.\n\nThis project'"'"'s recurring failure is not missing documentation but failing to find documentation that already exists, and occasionally finding a superseded version instead. A prior debugger dispatch re-derived a mechanism that plans/callout-outside-gaze/debug.md had already diagnosed and partly fixed.\($stale)\n\nPass this instruction on in the agent'"'"'s prompt if you are writing one -- an agent cannot follow a hook it never sees.")
  }
}'
