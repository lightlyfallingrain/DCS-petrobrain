#!/bin/bash
# Install this project's git hooks. Run once per clone:
#
#     .claude/scripts/install-git-hooks.sh
#
# Git hooks live in .git/hooks, which is not version controlled, so they cannot
# simply be committed. This script points .git/hooks at the tracked scripts in
# .claude/scripts/ so the behaviour travels with the repository and a change to
# a hook is reviewable like any other change.
#
# Installs:
#   pre-commit   graphify-dirty-flag.sh   -- records that docs changed
#   pre-commit   switch-reference-regen.sh -- regenerates body-layer's switch reference
#   post-commit  graphify-ast-refresh.sh  -- refreshes code structure in the graph
#   pre-commit   rule-check-hook.sh        -- checks staged body-layer rule files
#
# All fail open except rule-check-hook.sh, which blocks a commit whose rule
# files have errors (user: "command and commit hook"); it still skips when it
# cannot run, and `git commit --no-verify` bypasses it.
#
# Re-running replaces an older petrobrain block with the current one. If a hook
# already exists and is not ours, this appends rather than replacing it --
# silently discarding someone's existing hook would be worse than doing nothing.

set -uo pipefail

REPO=$(git rev-parse --show-toplevel 2>/dev/null) || {
    echo "not a git repository" >&2; exit 1; }
cd "$REPO" || exit 1

HOOKS="$REPO/.git/hooks"
mkdir -p "$HOOKS"

install_hook() {
    # Separate statements on purpose: bash expands a `local` command's entire
    # word list before performing any of its assignments, so referencing
    # $script in the same `local` that sets it is unbound under `set -u`.
    local name="$1"
    local script="$2"
    # A third argument "blocking" makes a failing script fail the hook.
    local on_fail="|| true"
    if [ "${3:-}" = "blocking" ]; then
        on_fail="|| exit 1"
    fi
    local marker="# petrobrain: $script"
    local path="$HOOKS/$name"
    # Run through bash: a sandbox checkout can drop the exec bit on the host,
    # and an exec-bit guard would then skip the hook without a word.
    local call="    bash \"\$(git rev-parse --show-toplevel)/.claude/scripts/$script\" $on_fail"

    if [ -f "$path" ] && grep -qF "$marker" "$path" 2>/dev/null; then
        if grep -qxF "$call" "$path"; then
            echo "  $name already installed"
            return
        fi
        # Replace an older form of our block; leave everything else untouched.
        local tmp
        tmp=$(mktemp) || return 1
        awk -v m="$marker" '
            $0 == m { skip = 1; next }
            skip { if ($0 == "fi") skip = 0; next }
            { print }
        ' "$path" | cat -s > "$tmp" && cat "$tmp" > "$path"
        rm -f "$tmp"
    fi

    if [ ! -f "$path" ]; then
        printf '#!/bin/bash\n' > "$path"
    fi

    {
        printf '\n%s\n' "$marker"
        printf 'if [ -f "$(git rev-parse --show-toplevel)/.claude/scripts/%s" ]; then\n' "$script"
        printf '%s\n' "$call"
        printf 'fi\n'
    } >> "$path"

    chmod +x "$path"
    echo "  $name installed"
}

echo "installing git hooks:"
install_hook pre-commit  graphify-dirty-flag.sh
install_hook pre-commit  switch-reference-regen.sh
install_hook post-commit graphify-ast-refresh.sh
install_hook pre-commit  rule-check-hook.sh blocking

echo
echo "To remove, edit .git/hooks/{pre,post}-commit and delete the petrobrain blocks."
