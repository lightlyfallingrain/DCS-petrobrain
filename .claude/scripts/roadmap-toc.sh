#!/bin/bash
# Table of contents for a split ROADMAP/ directory (docs/DOC_CONVENTIONS.md).
#
# ID-only filenames (AA-4.7.md, not AA-4.7-Press-to-readback-latency.md) mean `ls` on the
# directory is a column of bare IDs instead of a table of contents -- this restores the latter
# with standard bash tools, no generator, no index read needed: one line per entry, combining
# its first entry checkbox, the filename (the ID), and its own first H1 (the title).
# Entries without a readable checkbox are displayed unchecked.
# Rejected entries are displayed with Markdown strikethrough.
#
# Usage: .claude/scripts/roadmap-toc.sh <subproject>/ROADMAP/ [more-dirs...]
#   .claude/scripts/roadmap-toc.sh audio-adapter/ROADMAP/
#   .claude/scripts/roadmap-toc.sh */ROADMAP/ todo/backlog/
set -uo pipefail

if [ "$#" -eq 0 ]; then
    echo "usage: $0 <dir>/ROADMAP/ [more dirs...]" >&2
    exit 1
fi

FAIL=0
for dir in "$@"; do
    [ -d "$dir" ] || continue
    for f in "$dir"/*.md; do
        [ -f "$f" ] || continue
        base=$(basename "$f" .md)
        # Entry-ID shape, index files excluded. All three consumers of this shape (this file and
        # the two gates) spell it the same way, which is the property worth protecting -- see
        # docs/DOC_CONVENTIONS.md on the tooling cost of an irregular ID.
        printf '%s\n' "$base" | grep -qE '^[A-Z]+-[A-Za-z0-9.]+$' || continue
        title=$(awk '/^# /{sub(/^# [A-Za-z0-9.-]+ — /, ""); print; exit}' "$f")
        # An odd number of fence delimiters means the file has an unclosed fence -- fail loudly
        # rather than let the fence-stripping below hide the entry checkbox for the rest of
        # the file. Leading whitespace is allowed so an indented fence still counts.
        fence_count=$(grep -cE '^[[:space:]]*```' "$f")
        if [ $((fence_count % 2)) -ne 0 ]; then
            FAIL=1
            printf '[ ] %-10s %-70s %s\n' "$base" "$title" "!!UNBALANCED-FENCE!!"
            echo "roadmap-toc: $f -- unbalanced fenced code block ($fence_count delimiter(s)) -- cannot safely scan for status" >&2
            continue
        fi
        status=$(awk '
            /^[[:space:]]*```/ { fence = !fence; next }
            !fence && /^[[:space:]]*[-+*][[:space:]]+\[[ xX>~!]\]([[:space:]]|$)/ {
                checkbox = substr($0, index($0, "["), 3)
                # Rejections can be recorded in the first checked entry instead of its H1.
                if (checkbox ~ /[xX]/ && $0 ~ /(^|[^[:alnum:]_])REJECTED([^[:alnum:]_]|$)/) {
                    print "rejected"
                } else {
                    print checkbox
                }
                exit
            }
        ' "$f")
        case "$title" in
            "Rejected: "*|*" — REJECTED") status=rejected ;;
        esac
        if [ "$status" = rejected ]; then
            printf '~~%-10s %s~~\n' "$base" "$title"
        else
            printf '%s %-10s %s\n' "${status:-[ ]}" "$base" "$title"
        fi
    done
done
exit "$FAIL"
