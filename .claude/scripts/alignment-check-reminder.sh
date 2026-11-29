#!/usr/bin/env bash
# PreToolUse on Agent: make the two alignment checks fire at the moments they are owed.
#
#   architect dispatch   -> goal-aligner's GOAL check should already exist
#   implementer dispatch -> plan-aligner's PLAN check should already exist
#
# Why: goal-aligner and plan-aligner (docs/BEHAVIOUR_ALIGNMENT.md, user direction 2026-10-30)
# catch a goal or plan that is correct about everything except why it is being done -- a debug
# view drawing the scan plan instead of the actual gaze, a ground unit at ownship elevation, a
# missile aimed at a group centroid. Each of those survived every other gate because each gate
# checks something else, so the check is only worth anything if it actually runs, and a rule
# that has to be remembered at dispatch time is the shape this project keeps breaking
# (AGENTS.md, "Where work happens").
#
# Quiet when the check is on record: it looks for plans/<feature>/alignment.md in any worktree
# (the file usually lives in the feature's worktree, not the root) and stays silent if the
# section is there. For an implementer the check must also be current: if any worktree's
# plan.md was committed (or is dirty) after the newest commit to alignment.md, an amendment
# landed unchecked and it reminds again (user direction, 2026-11-29). So it nags once per plan
# change, not once per stage.
#
# Advisory only: injects context, always exits 0. Never blocks a dispatch -- the user may have
# waived the check, and a hook that refused would be the hook overruling them.
set -euo pipefail

input=$(cat)
role=$(echo "$input" | jq -r '.tool_input.subagent_type // empty' 2>/dev/null || true)
prompt=$(echo "$input" | jq -r '.tool_input.prompt // empty' 2>/dev/null || true)

case "$role" in
    architect) section="## Goal check"; which="GOAL" ;;
    implementer) section="## Plan check"; which="PLAN" ;;
    *) exit 0 ;;
esac

PROJECT_DIR="${CLAUDE_PROJECT_DIR:-.}"
feature=$(printf '%s' "$prompt" | grep -oE 'plans/[A-Za-z0-9._-]+/' | head -1 || true)

# Implementers are dispatched once per stage; without a named plan there is nothing to look
# up, and repeating the reminder every stage would train it out of being read.
if [ -z "$feature" ] && [ "$role" = implementer ]; then
    exit 0
fi

if [ -n "$feature" ]; then
    found=""
    newest_plan=0
    newest_plan_wt=""
    newest_align=0
    while IFS= read -r wt; do
        f="$wt/${feature}alignment.md"
        if [ -f "$f" ] && grep -q "^$section" "$f"; then
            found=yes
            [ "$role" = architect ] && exit 0
            t=$(git -C "$wt" log -1 --format=%ct -- "${feature}alignment.md" 2>/dev/null || true)
            [ -n "$t" ] && [ "$t" -gt "$newest_align" ] && newest_align=$t
        fi
        if [ -f "$wt/${feature}plan.md" ]; then
            t=$(git -C "$wt" log -1 --format=%ct -- "${feature}plan.md" 2>/dev/null || true)
            if [ -n "$(git -C "$wt" status --porcelain -- "${feature}plan.md" 2>/dev/null)" ]; then
                t=$(date +%s)
            fi
            if [ -n "$t" ] && [ "$t" -gt "$newest_plan" ]; then
                newest_plan=$t
                newest_plan_wt=$wt
            fi
        fi
    done < <(git -C "$PROJECT_DIR" worktree list --porcelain 2>/dev/null | sed -n 's/^worktree //p')
    # Implementer: the plan check must also be newer than the newest plan.md in any worktree.
    # One check per feature went quiet for ~15 BL-16 amendments, and the two unchecked ones
    # (uncapping the terrain branch, over U21's goal-height clearance) interacted into two
    # out-of-control upsets. User, 2026-11-29: run plan-aligner more often.
    if [ -n "$found" ]; then
        if [ "$newest_align" -ge "$newest_plan" ]; then
            exit 0
        fi
        where="${feature}plan.md (in $newest_plan_wt) changed after the last commit to ${feature}alignment.md: the newest amendment has no plan check. Every amendment gets one, not only the first plan."
    else
        where="No \"$section\" section found in ${feature}alignment.md in any worktree."
    fi
else
    where="The prompt names no plans/<feature>/ directory, so whether a goal check exists cannot be looked up."
fi

if [ "$role" = architect ]; then
    next="Dispatch goal-aligner first (subagent_type \"goal-aligner\", isolation \"worktree\"; after Explore if one runs), then hand Architect its why, player expectations and open assumptions. After the plan lands, plan-aligner checks the plan against them before any implementer."
else
    next="Dispatch plan-aligner (subagent_type \"plan-aligner\", isolation \"worktree\") before implementation starts."
fi

jq -n --arg role "$role" --arg which "$which" --arg where "$where" --arg next "$next" '{
  hookSpecificOutput: {
    hookEventName: "PreToolUse",
    additionalContext: ("ALIGNMENT CHECK (\($role) dispatch): the \($which) alignment check is owed before this. \($where)\n\n\($next)\n\nThe alignment roles check ideas, not technique: why is this being done, and does it deliver what the player would want and expect in DCS World, for the Mi-24P? MISALIGNED means reassess the goal or plan before going on, with the user where only they can answer. Skip only for work with no behavioural content (refactor, tooling, docs), or when the user has waived it -- and say which. docs/BEHAVIOUR_ALIGNMENT.md.")
  }
}'
