#!/bin/bash
# Consistency check for split roadmap/backlog entries (docs/DOC_CONVENTIONS.md).
#
# Three checks, over every */ROADMAP/ and todo/backlog/ directory found on disk (discovered,
# never enumerated -- the same rule this project applies to subprojects generally):
#
#   1. Every [[ID]] wikilink in a converted tree resolves to an existing <ID>.md, ANYWHERE in the
#      union of converted directories -- not just the directory the link was written from. A
#      cross-subproject link (`[[AA-3]]` written from `aircraft-layer/research/`, or from inside
#      a `plans/*/plan.md` carrying a doc-provenance block) is a normal, correct thing to write.
#      Checking each directory against only its own ID set would report it as dangling, and a
#      gate that cries wolf is a gate that gets bypassed.
#   2. Every entry file's name matches <ID>.md, where <ID> is the first token of its own H1.
#
# The ID shape, which is what tells an entry file from an index file in all three checks, is
# `<PREFIX>-<n...>` and nothing else (world-model's milestones are `WM-M<n>`; see
# docs/DOC_CONVENTIONS.md). It stays enumerated rather than loosened to `^[A-Z]`, which would
# also match a stray `README.md` or `RUN.md` dropped into one of these directories and check it
# as an entry. A filename matching neither shape is not skipped: check 0 below fails the gate
# on it. Otherwise checks 2 and 3 would skip it silently while check 1 went loud on its links --
# and acting on the loud half would delete correct links.
#   3. Every entry file appears in exactly one index (*-roadmap.md / *-backlog.md) in its
#      directory, as a relative Markdown link or legacy [[ID]] link -- an orphaned entry is as much a defect as a dangling link,
#      and an entry linked from two indexes in the same directory is a defect in the other
#      direction: docs/DOC_CONVENTIONS.md says "exactly one." This check stays per-directory on
#      purpose -- an index only ever lists entries from its own directory, so "exactly one" is a
#      per-directory fact, unlike check 1's resolution target.
#
# This gate still only scans [[ID]] links written inside the converted directories themselves
# (hand-written cross-references, **Depends on:** lines). A doc-provenance-generated block
# outside those directories (a research note, an acceptance card, a plan.md) is checked by
# doc-provenance-gate.sh instead, against the same union of IDs.
#
# Run standalone: .claude/scripts/roadmap-entry-consistency-gate.sh
# Exit 0 and silent on success; exit 1 with every offending file named on failure.
set -uo pipefail

# The current checkout, not the session root: commits happen in worktrees.
REPO="$(git rev-parse --show-toplevel 2>/dev/null)"
[ -n "$REPO" ] && cd "$REPO" 2>/dev/null || exit 1

FAIL=0

# Discover every split directory: a */ROADMAP/ next to a pyproject.toml, plus the two under
# todo/, which has no pyproject.toml and no ROADMAP.md of its own and so cannot be found by the
# loop. Missing either would let a dangling link or an orphaned entry there pass.
DIRS=""
for d in */pyproject.toml; do
    sub="${d%/pyproject.toml}"
    [ -d "$sub/ROADMAP" ] && DIRS="$DIRS $sub/ROADMAP"
done
# A roadmap can exist before its code does (ROADMAP/ and no pyproject.toml). Its sentinel
# pointer is what marks it, so find it by that.
for p in */ROADMAP.md; do
    sub="${p%/ROADMAP.md}"
    [ -f "$sub/pyproject.toml" ] && continue
    [ -d "$sub/ROADMAP" ] && head -1 "$p" | grep -qF '<!-- split-roadmap: see ROADMAP/ -->' \
        && DIRS="$DIRS $sub/ROADMAP"
done
for extra in todo/backlog todo/todo; do
    [ -d "$extra" ] && DIRS="$DIRS $extra"
done

[ -z "$DIRS" ] && exit 0

# All known IDs, across every converted directory -- the union check 1 resolves against,
# because an ID lives in exactly one directory but is a legal link target from any of them (or
# from outside them entirely).
ALL_IDS=""
for dir in $DIRS; do
    ALL_IDS="$ALL_IDS
$(find "$dir" -maxdepth 1 -name '*.md' -exec basename {} .md \; \
    | grep -E '^[A-Z]+-[A-Za-z0-9.]+$' || true)"
done

for dir in $DIRS; do
    # Known IDs for THIS directory only -- still needed for check 3, which is a per-directory
    # fact (an index only ever lists its own directory's entries). Check 1 below uses ALL_IDS.
    ids=$(find "$dir" -maxdepth 1 -name '*.md' -exec basename {} .md \; \
        | grep -E '^[A-Z]+-[A-Za-z0-9.]+$' || true)

    # Check 2: filename vs. own H1 first token.
    #
    # Check 0, inline below, is the one that keeps checks 2 and 3 honest. Every file in a split
    # directory must be either an entry (ID-shaped name) or a known index shape; anything else
    # is reported rather than skipped, so an unanticipated filename shape fails the gate instead
    # of disappearing from it (see the header).
    for f in "$dir"/*.md; do
        [ -f "$f" ] || continue
        base=$(basename "$f" .md)
        if ! printf '%s\n' "$base" | grep -qE '^[A-Z]+-[A-Za-z0-9.]+$'; then
            case "$base" in
                *-roadmap|*-backlog|*-tasks) ;;  # a known index shape, legitimately not an entry
                *)
                    FAIL=1
                    echo "roadmap-entry-consistency-gate: $f -- neither an ID-shaped entry name nor a known index shape (*-roadmap.md, *-backlog.md, *-tasks.md); it would be skipped by every other check in this gate" >&2
                    ;;
            esac
            continue
        fi
        h1=$(grep -m1 '^# ' "$f" || true)
        h1_id=$(printf '%s' "$h1" | sed -E 's/^# +//' | awk '{print $1}')
        if [ "$h1_id" != "$base" ]; then
            FAIL=1
            echo "roadmap-entry-consistency-gate: $f -- filename ID '$base' does not match H1 first token '$h1_id'" >&2
        fi
    done

    # Check 1: every [[target]] across every file in this directory resolves to a known ID,
    # anywhere in the union across all converted directories (not just this one).
    links=$(grep -rohE '\[\[[A-Za-z0-9._-]+\]\]' "$dir" 2>/dev/null | sed -E 's/\[\[|\]\]//g' | sort -u)
    # Read line by line rather than `for target in $links`, which word-splits. Safe today only
    # because the capture class above excludes whitespace; if it is ever widened, the unquoted
    # form turns one link into two bogus targets and reports two dangling links instead of
    # checking one. Process substitution, not a pipe, so FAIL=1 survives the loop (see the
    # sibling tag gate's note on why that distinction is the difference between a gate and a
    # gate-shaped no-op).
    while IFS= read -r target; do
        [ -n "$target" ] || continue
        # Feed grep directly so a successful early match cannot turn an
        # upstream SIGPIPE into a failed lookup under pipefail.
        if ! grep -qxF "$target" <<< "$ALL_IDS"; then
            FAIL=1
            echo "roadmap-entry-consistency-gate: $dir -- dangling link [[$target]], no $target.md in any converted directory" >&2
        fi
    done < <(printf '%s\n' "$links")

    # Check 3: every entry has a relative Markdown link or legacy [[ID]] link in exactly one index in this directory --
    # zero is an orphan, more than one is a duplicate (both are defects).
    for id in $ids; do
        count=0
        # Index filename shapes. `*-tasks.md` covers todo/todo/todo-tasks.md: that directory's
        # source document is neither a roadmap nor a backlog, and it cannot be called
        # `todo-todo.md`/`todo.md` (basename collision in Obsidian's single-vault namespace).
        for idx in "$dir"/*-roadmap.md "$dir"/*-backlog.md "$dir"/*-tasks.md; do
            [ -f "$idx" ] || continue
            if grep -qF -e "($id.md)" -e "(./$id.md)" -e "[[$id]]" "$idx"; then
                count=$((count + 1))
            fi
        done
        if [ "$count" -eq 0 ]; then
            FAIL=1
            echo "roadmap-entry-consistency-gate: $dir -- $id.md is not linked from any index in this directory" >&2
        elif [ "$count" -gt 1 ]; then
            FAIL=1
            echo "roadmap-entry-consistency-gate: $dir -- $id.md is linked from $count indexes in this directory, expected exactly one" >&2
        fi
    done
done

[ "$FAIL" -eq 0 ] && echo "roadmap-entry-consistency-gate: OK"
exit "$FAIL"
