#!/bin/bash
# Accepted-items ledger: every user-accepted decision in a plan must be accounted for in the
# implementation log before a review or DoD report is committed.
#
# Usage:
#   .claude/scripts/accepted-items-ledger.sh plans/<feature>          # standalone, exit 1 on a gap
#   (as a PreToolUse hook on `git commit`, no argument: checks every plans/<feature>/ whose
#    review.md or dod-check.md is staged, and blocks the commit on a gap)
#
# WHY. Retro 2026-11-13 (reviewer, security, dod, orchestrator all named it independently): an
# item the user accepted in plan.md's "Decisions Requiring User Input" can survive several
# role passes unbuilt, because every reader checks the work that was done and nobody holds the
# list of what was promised. BR-2's U4 ("fold BR-B2/BR-B3 into Stage 2", accepted 2026-11-01)
# went through Stage 0, 1, 2 and two Reviewer passes without landing, and was caught only by
# Security reading the two call sites. DoD's own memory records an earlier instance of the same
# shape (an accepted deliverable surviving three approved passes). A record of a check is not
# the check; this is the check.
#
# WHAT IT CHECKS, exactly. In plans/<feature>/plan.md, inside the "Decisions Requiring User
# Input" section, every item whose id is spelled `**U<n>` (architect.md's output format). If
# that section carries an `**Answered` line (the user has decided), each U<n> must be named at
# least once in plans/<feature>/implementation.md -- as built, or as explicitly deferred with
# where it goes. A U<n> that implementation.md never mentions is the gap. The script prints the
# implementation.md lines that name each item so the Reviewer / DoD reads them; "mentioned" is
# the mechanical floor, "built or deferred to a named stage" is the reader's half
# (reviewer.md checklist, dod.md).
#
# A plan with no `**U<n>` ids, or no `**Answered` line, is reported and passes: the ledger can
# only see what is numbered. That is why architect.md now numbers user decisions U<n>.
set -uo pipefail

# Hook mode (no argument) reads the PreToolUse JSON from stdin once, here; standalone mode has an
# argument and no stdin.
if [ $# -eq 0 ]; then input=$(cat); else input=""; fi
# Resolve the repository from the hook payload's `cwd`, which follows the session, NOT from
# $CLAUDE_PROJECT_DIR, which is root-fixed (AGENTS.md rule 4). Every commit has happened in a
# worktree since 2026-10-09, so the old form ran `git diff --cached` against the root's index,
# i.e. main's clean tree, and passed silently on every worktree commit. Found by the 2026-11-14
# integrity audit (Tier 1 #1), reproduced with the real payload. $CLAUDE_PROJECT_DIR is still
# the right thing for locating sibling scripts.
# The payload's cwd is the SESSION's directory; `cd <worktree> && git commit` runs git elsewhere.
# hook-git-dir.py applies the command's own `cd`/`git -C` (2026-11-16: the main loop's worktree
# commits were passing this gate unchecked). Falls back to the payload cwd, then pwd.
_cwd=$(printf '%s' "$input" | python3 "$(dirname "$0")/hook-git-dir.py" 2>/dev/null); [ -n "$_cwd" ] || _cwd=$(pwd)
REPO=$(git -C "$_cwd" rev-parse --show-toplevel 2>/dev/null)
[ -n "$REPO" ] && cd "$REPO" 2>/dev/null || exit 0

check_feature() {
    local dir="$1"
    local plan="$dir/plan.md" impl="$dir/implementation.md"
    local plan_text impl_text
    if [ $# -gt 1 ] && [ "$2" = "--staged" ]; then
        plan_text=$(git show ":$plan" 2>/dev/null) || return 0
        impl_text=$(git show ":$impl" 2>/dev/null) || impl_text=""
    else
        [ -f "$plan" ] || return 0
        plan_text=$(cat "$plan")
        impl_text=$(cat "$impl" 2>/dev/null) || impl_text=""
    fi

    # The decisions section: from its heading to the next heading of the same or higher level.
    # Case-insensitive (2026-12-02 integrity audit, Tier 1 #4): six plans write "Decisions requiring
    # user input", and an exact-case match skipped them silently with exit 0 -- BL-B124's U1/U2
    # passed unchecked. A gate that misses its section must not look like a gate that passed.
    local section
    section=$(printf '%s\n' "$plan_text" | awk '
        tolower($0) ~ /^#+ *decisions requiring user input/ { on=1; lvl=length($1); print; next }
        on && /^#+ / { if (length($1) <= lvl) exit }
        on { print }
    ')
    [ -n "$section" ] || return 0

    local ids
    ids=$(printf '%s\n' "$section" | grep -oE '\*\*U[0-9]+' | tr -d '*' | sort -u -V)
    if [ -z "$ids" ]; then
        echo "ledger $dir: decisions section has no U<n> ids -- nothing to check mechanically; read it by hand." >&2
        return 0
    fi
    if ! printf '%s\n' "$section" | grep -qiE '^\*\*Answered'; then
        echo "ledger $dir: decisions $(echo "$ids" | tr '\n' ' ')not yet answered (no **Answered line) -- nothing accepted to check." >&2
        return 0
    fi
    if [ -z "$impl_text" ]; then
        echo "ledger $dir: accepted $(echo "$ids" | tr '\n' ' ')but no implementation.md -- every accepted item is unaccounted for." >&2
        return 1
    fi

    local rc=0 id
    for id in $ids; do
        local hits
        hits=$(printf '%s\n' "$impl_text" | grep -nE "(^|[^A-Za-z0-9])${id}([^0-9]|$)" | head -1)
        if [ -z "$hits" ]; then
            echo "ledger $dir: accepted $id is never named in implementation.md -- built, or deferred to a named stage? Say which there." >&2
            rc=1
        fi
    done
    [ "$rc" -ne 0 ] || echo "ledger $dir: accepted IDs accounted for; independently verify delivery." >&2
    return $rc
}

if [ $# -gt 0 ]; then
    check_feature "${1%/}"
    exit $?
fi

# Hook mode: `input` holds the PreToolUse JSON (read at the top). Only a `git commit` with a staged review.md or
# dod-check.md under plans/ is a report-commit; everything else passes silently.
cmd=$(printf '%s' "$input" | jq -r '.tool_input.command // empty' 2>/dev/null)
printf '%s' "$cmd" | grep -qE '(^|[;&|][[:space:]]*)[[:space:]]*git[[:space:]]+([^;&|]*[[:space:]])?commit([[:space:]]|$)' || exit 0

features=$(git diff --cached --name-only 2>/dev/null \
    | grep -E '^plans/[^/]+/(review|risk-review|dod-check)\.md$' | cut -d/ -f1-2 | sort -u)
[ -n "$features" ] || exit 0

out=""; fail=0
for f in $features; do
    o=$(check_feature "$f" --staged 2>&1) || fail=1
    out="$out$o"$'\n'
done

if [ "$fail" -eq 1 ]; then
    printf '{"hookSpecificOutput":{"hookEventName":"PreToolUse","permissionDecision":"deny","permissionDecisionReason":%s}}' "$(printf 'Accepted-items ledger: an accepted plan decision is unaccounted for in implementation.md. A review or DoD report cannot be committed over it (check accepted scope). Either the item was built -- then log it there with the commit and test -- or it was deferred -- then say to which stage or ID. Then commit again.\n\n%s' "$out" | jq -Rs .)"
    exit 0
fi
# Pass: surface what was found so the reader sees the lines, not just a green light.
jq -n --arg ctx "Accepted-items ledger (advisory, passed):"$'\n'"$out" \
    '{hookSpecificOutput:{hookEventName:"PreToolUse",additionalContext:$ctx}}'
exit 0
