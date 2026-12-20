#!/usr/bin/env bash
# PreToolUse on `Agent`: refuse a dispatch whose prompt names a commit sha that
# does not exist in this repository.
#
# Why a gate and not a reminder: dispatch prompts are an unverified input
# channel into an agent's work. Most of it is prose and cannot be checked
# mechanically; a sha can, and an invented one silently sends an agent to the
# wrong code -- a whole run spent on the wrong tree, reported as a clean
# result. AGENTS.md has every agent verify its HEAD against the sha it was
# given; this closes the other half: that the sha is real in the first place.
#
# **Heuristic, deliberately conservative.** A candidate must be 7-40 characters
# of `[0-9a-f]`, word-bounded, **and contain at least one digit AND at least
# one letter a-f**. Both halves are load-bearing:
#
#   * the digit keeps **English words** out -- "deadbeef", "facade", "decade"
#     and "effaced" are all pure hex letters;
#   * the letter keeps **long decimal numbers** out -- float round-trip values
#     like `10000.049999999999` contain word-bounded all-digit hex runs.
#
# False negatives are fine here, and the letter requirement buys one: a real
# abbreviated sha that happens to be all digits (~3.7% of 7-character shas)
# will not be checked. That is the right trade -- this is a backstop for an
# error that already has a human-readable symptom, not a completeness claim,
# and a gate that cries wolf over arithmetic is a gate people route around.
#
# **Agent ids are exempt; they are never commits.** An agent's own worktree is
# `.claude/worktrees/agent-<id>` and its branch `worktree-agent-<id>`, and an id
# like `a13b4c404c93895dc` matches the rule above -- so without the exemption an
# isolated agent could not delegate with a prompt naming its own directory.
# Stripping `agent-<hex>` before extracting candidates covers both forms. It
# cannot mask a real sha unless someone writes `agent-<sha>`, which nothing here
# uses for a commit.
set -uo pipefail

input=$(cat)

prompt=$(printf '%s' "$input" | jq -r '.tool_input.prompt // empty' 2>/dev/null || true)
[ -z "$prompt" ] && exit 0

REPO="${CLAUDE_PROJECT_DIR:-$(git rev-parse --show-toplevel 2>/dev/null)}"
[ -n "$REPO" ] || exit 0
cd "$REPO" 2>/dev/null || exit 0

# Candidates: word-bounded 7-40 hex runs with at least one digit AND one a-f,
# after removing `agent-<hex>` ids -- an agent's own worktree path and branch
# name, which are never commits. See the agent-id exemption in the header.
candidates=$(printf '%s' "$prompt" \
    | sed -E 's/agent-[0-9a-f]{7,40}//g' \
    | grep -oE '\b[0-9a-f]{7,40}\b' \
    | grep -E '[0-9]' \
    | grep -E '[a-f]' \
    | sort -u || true)
[ -z "$candidates" ] && exit 0

bad=""
while IFS= read -r sha; do
    [ -z "$sha" ] && continue
    # `cat-file -t` is the cheapest existence check that does not also accept
    # a ref name or a path, which `rev-parse` would.
    if ! git cat-file -t "$sha" >/dev/null 2>&1; then
        bad="${bad}${bad:+ }${sha}"
    fi
done <<< "$candidates"

[ -z "$bad" ] && exit 0

for sha in $bad; do
    printf 'DISPATCH BLOCKED: the prompt names %s, which is not an object in this repository.\n' "$sha" >&2
done
cat >&2 <<'EOF'

An agent given a sha that does not exist either stops (wasting the run) or --
worse -- works on whatever its worktree happened to check out and reports a
plausible result against the wrong code. That has happened three times on this
project; see AGENTS.md "Where work happens", rule 4.

Fix it at the source rather than removing the sha:

  git rev-parse <branch>            # the tip you actually mean
  git log --oneline -1 <branch>

Then dispatch again with the sha that command printed. If the hex string is not
a commit at all (a fixture value, a hash in sample data), reword it so it is not
a bare 7-40 character hex token -- e.g. wrap it in backticks with a prefix like
"sha256:" -- and this gate will stop matching it.
EOF
exit 2
