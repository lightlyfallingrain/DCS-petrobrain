#!/bin/bash
# Hook script: PreToolUse gate on `git push`. Mechanical backstop for the rule in
# .claude/skills/merge/SKILL.md and .claude/agents/dod.md: a feature merge into main must update the
# relevant roadmap ENTRY FILE (<subproject>/ROADMAP/<ID>.md, or root ROADMAP.md) in the same push
# -- not the subproject ROADMAP.md pointer, see "A roadmap update counts only if" below. A skipped
# roadmap step otherwise drifts stale silently across merges. Fails open on any error or
# uncertainty -- this is a safety net, not a hard requirement, and a script bug must never block
# a legitimate push.
set -uo pipefail

# Under `set -u`, `cd "$CLAUDE_PROJECT_DIR" || exit 0` aborts the shell at expansion time when the
# variable is unset, never reaching its own `|| exit 0` -- so it is written the way the sibling
# gates in this directory write it.
input=$(cat)
cmd=$(printf '%s' "$input" | jq -r '.tool_input.command // empty' 2>/dev/null)
printf '%s' "$cmd" | grep -qE '\bgit\b[^;&|]*\bpush\b' || exit 0
# Resolve the repository git will actually run in: hook-git-dir.py applies the command's own
# `cd`/`git -C`, falling back to the payload's `cwd` (the session's directory), then pwd. Never
# $CLAUDE_PROJECT_DIR: it is fixed to the root while work runs in worktrees.
_cwd=$(printf '%s' "$input" | python3 "$(dirname "$0")/hook-git-dir.py" 2>/dev/null); [ -n "$_cwd" ] || _cwd=$(pwd)
REPO=$(git -C "$_cwd" rev-parse --show-toplevel 2>/dev/null)
[ -n "$REPO" ] && cd "$REPO" 2>/dev/null || exit 0

branch=$(git rev-parse --abbrev-ref HEAD 2>/dev/null) || exit 0
[ "$branch" != "main" ] && exit 0

range=""
if git rev-parse origin/main >/dev/null 2>&1; then
    range="origin/main..HEAD"
else
    exit 0
fi

# Root status row follows every milestone completion (user: "add a rule to update it at
# merges"). "Update the row if the phase changed" is a judgement call that does not get made, so
# this is mechanical: a push that flips a MILESTONE entry (<sub>/ROADMAP/<P>-<n>.md or
# <P>-M<n>.md; backlog -B and work -W items do not count) to [x] must also touch root
# ROADMAP.md. Fails open like the rest.
# The first top-level checkbox is the milestone status. Compare both revisions
# so editing the text of a completed milestone does not count as completion.
done_flips=""
while read -r path; do
    [ -n "$path" ] || continue
    printf '%s\n' "$path" | grep -qE '^[^/]+/ROADMAP/[A-Z]+-M?[0-9][0-9.]*\.md$' || continue
    before=$(git show "origin/main:$path" 2>/dev/null | grep -im1 -E '^[-*] \[[][ x~?>]\]' || true)
    after=$(git show "HEAD:$path" 2>/dev/null | grep -im1 -E '^[-*] \[[][ x~?>]\]' || true)
    if printf '%s\n' "$after" | grep -qiE '^[-*] \[x\]' \
       && ! printf '%s\n' "$before" | grep -qiE '^[-*] \[x\]'; then
        done_flips="${done_flips} $(basename "$path" .md)"
    fi
done < <(git diff --name-only "$range" 2>/dev/null)
if [ -n "$done_flips" ] \
   && ! git diff --name-only "$range" 2>/dev/null | grep -qx 'ROADMAP.md' \
   && ! git log --format=%B "$range" 2>/dev/null | grep -qi '\[root-roadmap: n/a\]'; then
    reason="This push marks milestone(s)${done_flips} complete but does not touch root ROADMAP.md. Every milestone completion updates that subproject's row in root ROADMAP.md's status table, in the fixed shape: phase · last milestone done (date) · next · index link (root ROADMAP.md; .claude/skills/merge/SKILL.md). Fix: update the row, commit, push again. Deliberate exception (the row is already current): add '[root-roadmap: n/a]' to a commit message in this push."
    printf '{"hookSpecificOutput":{"hookEventName":"PreToolUse","permissionDecision":"deny","permissionDecisionReason":%s}}' "$(printf '%s' "$reason" | jq -Rs .)"
    exit 0
fi

merge_commits=$(git log --merges --format=%H "$range" 2>/dev/null) || exit 0
[ -z "$merge_commits" ] && exit 0

# Which paths mark a merge as "looks like a feature merge"? DISCOVERED, NOT
# ENUMERATED: a hardcoded subproject list lets a merge touching only an unlisted
# subproject's src/ land with no roadmap update and nothing saying so.
subproject_src_pattern=""
# Candidates from subprojects.sh --code; glob fallback, as in commit-quality-gate.sh, if the
# script is missing.
SUBS=$(bash "$(dirname "$0")/subprojects.sh" --code 2>/dev/null) || SUBS=""
[ -n "$SUBS" ] || SUBS=$(for d in */; do printf '%s\n' "${d%/}"; done)
for sub in $SUBS; do
    [ -d "$sub/src" ] && [ -d "$sub/tests" ] || continue
    subproject_src_pattern="${subproject_src_pattern}|^${sub}/src/"
done
subproject_src_pattern="${subproject_src_pattern#|}"
# No discoverable subproject: fail open rather than guess (this is a safety net).
[ -z "$subproject_src_pattern" ] && exit 0
feature_merge_pattern="${subproject_src_pattern}|^plans/[^/]+/dod-check\.md$"

needs_roadmap=0
for m in $merge_commits; do
    parent1=$(git rev-parse "${m}^1" 2>/dev/null) || continue
    touched=$(git diff --name-only "$parent1" "$m" 2>/dev/null) || continue
    if printf '%s\n' "$touched" | grep -qE "$feature_merge_pattern"; then
        needs_roadmap=1
        break
    fi
done

[ "$needs_roadmap" -eq 0 ] && exit 0

# A roadmap update counts only if it landed where something reads it.
#
# Every subproject's ROADMAP.md is a four-line pointer (docs/DOC_CONVENTIONS.md, "Split entry
# documents"), so a write into one changes nothing a reader or a `grep` will find -- while
# satisfying any gate that merely looks for the name.
#
# An entry file under <sub>/ROADMAP/ always counts. A bare ROADMAP.md counts only if
# roadmap-source.sh says it is not a pointer: root ROADMAP.md is the repo's only unsplit roadmap,
# and deferring to the resolver instead of spelling that out here keeps this correct if another
# document splits later. A path that no longer exists in the working tree cannot be resolved and
# does not count -- a deletion is not a roadmap update. Fails open if the resolver is missing,
# like every other uncertainty in this script.
RESOLVER="$REPO/.claude/scripts/roadmap-source.sh"
roadmap_touched() {
    local path
    while read -r path; do
        [ -n "$path" ] || continue
        case "$path" in
            ROADMAP/*.md|*/ROADMAP/*.md) return 0 ;;
            ROADMAP.md|*/ROADMAP.md)
                [ -f "$path" ] || continue
                [ -f "$RESOLVER" ] || return 0
                # --is-pointer exits 0 if it IS a pointer (so it does not count), 1 if it is not.
                bash "$RESOLVER" --is-pointer "$path" >/dev/null 2>&1 || return 0
                ;;
        esac
    done
    return 1
}

range_touched=$(git diff --name-only "$range" 2>/dev/null) || exit 0
if printf '%s\n' "$range_touched" | roadmap_touched; then
    exit 0
fi

# Deliberate-exception escape hatch: a commit message in range acknowledging this explicitly
# (e.g. a pure side-quest/bookkeeping merge with no milestone to record) bypasses the block
# instead of leaving no way through short of editing this script.
range_log=$(git log --format=%B "$range" 2>/dev/null) || exit 0
if printf '%s\n' "$range_log" | grep -qi '\[roadmap: n/a\]'; then
    exit 0
fi

reason="This push includes a merge commit that looks like a feature merge (touches a subproject's src/ or a plans/*/dod-check.md) but no roadmap ENTRY FILE is touched anywhere in the commits being pushed. The merge skill and dod.md require the relevant roadmap entry to be updated in the same push as the merge. Fix: commit the milestone's own entry file -- <subproject>/ROADMAP/<ID>.md, found with '.claude/scripts/roadmap-source.sh --dir <subproject>/ROADMAP.md' -- before pushing. Root ROADMAP.md also counts, and is the only roadmap in the repo you edit directly. Writing into a <subproject>/ROADMAP.md POINTER does NOT count: it changes nothing a reader or a grep will find. Deliberate exception (no milestone to record): add '[roadmap: n/a]' to a commit message in this push and push again."
printf '{"hookSpecificOutput":{"hookEventName":"PreToolUse","permissionDecision":"deny","permissionDecisionReason":%s}}' "$(printf '%s' "$reason" | jq -Rs .)"
