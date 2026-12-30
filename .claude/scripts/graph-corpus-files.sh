#!/bin/bash
# Emit the knowledge graph's corpus: one repo-relative path per line.
#
# The corpus is a *selection*, not a directory -- current-state design
# documentation only -- and it is emitted as real repo-relative paths, never a
# copied mirror:
#
#   1. **The extraction cache keys on paths.** Cache entries are keyed by the
#      source_file recorded on each node, a repo-relative path; mirror paths
#      would miss every time and make an incremental update worthless.
#   2. **Node ids inherit the path.** A staging directory's name would leak into
#      the graph's own vocabulary.
#
# Deliberately excluded, each for its own reason:
#   plans/archive/          superseded by definition (excluded if present)
#   plans/* (except active) intent rather than outcome; nothing marks which
#                           parts the implementation later contradicted
#   .claude/agent-memory/   recalled automatically; not reference material
#   .claude/worktrees/      stale duplicate checkouts that would double nodes
#   docs/status/*.html      generated
#
# graph-local-extract.txt files are NOT excluded: they are in the corpus, and a local model
# extracts them at night instead of Claude. /graph-refresh subtracts them from what it sends
# to Claude.

set -uo pipefail

REPO="${CLAUDE_PROJECT_DIR:-$(git rev-parse --show-toplevel 2>/dev/null)}"
[ -n "$REPO" ] && cd "$REPO" 2>/dev/null || exit 1

ACTIVE_PLAN="${GRAPH_ACTIVE_PLAN:-plans/inbound-speech}"

{
    # Root governance documents
    for f in CLAUDE.md AGENTS.md ROADMAP.md; do
        [ -f "$f" ] && printf '%s\n' "$f"
    done

    # Harvested insights: one file per topic plus the index. NOTES.md itself is
    # a pointer and is left out, as the split ROADMAP.md pointers are -- the
    # redirect stub carries no content.
    find notes -name '*.md' 2>/dev/null

    # Concept and process documentation, excluding generated status pages
    find docs -name '*.md' -not -path 'docs/status/*' 2>/dev/null
    [ -f docs/status/README.md ] && printf '%s\n' docs/status/README.md
    find docs/acceptance -name '*.md' 2>/dev/null

    # Backlog
    find todo -name '*.md' 2>/dev/null

    # Every subproject's own contract, roadmap and backlog.
    #
    # BACKLOG.md is listed explicitly because it is not implied by the other
    # two. A file moving out of the graph produces no error -- only an answer
    # that no longer mentions it.
    # Scoped to real subprojects (the ones with a pyproject.toml, which is the
    # mechanical definition root CLAUDE.md uses) rather than a bare */ glob.
    # On a case-insensitive filesystem (macOS) */BACKLOG.md also matches
    # todo/backlog.md and lists it a second time under a spelling that does
    # not exist on disk -- two corpus entries for one file, a path-keyed cache
    # mismatch.
    # A subproject's own docs/ is included too, not just its three top-level
    # files: splitting a document (e.g. body-layer/docs/STRUCTURE.md out of
    # body-layer/CLAUDE.md) is a normal way to keep CLAUDE.md readable, so the
    # corpus has to follow content rather than enumerate filenames.
    for d in */pyproject.toml; do
        sub="${d%/pyproject.toml}"
        for f in ROADMAP CLAUDE BACKLOG; do
            [ -f "$sub/$f.md" ] && printf '%s\n' "$sub/$f.md"
        done
        # A split roadmap/backlog (see docs/DOC_CONVENTIONS.md) moves its
        # content from ROADMAP.md/BACKLOG.md into per-entry files under
        # ROADMAP/, leaving the top-level file a 4-line pointer. Follow the
        # directory, not just the filename, or the split silently drops the
        # content out of the corpus.
        find "$sub/ROADMAP" -name '*.md' 2>/dev/null
        find "$sub/docs" -name '*.md' 2>/dev/null
    done 2>/dev/null
    # A roadmap can exist before its code does (ROADMAP/ and no
    # pyproject.toml); the sentinel pointer marks it. Same rule as
    # roadmap-entry-consistency-gate.sh's discovery.
    for p in */ROADMAP.md; do
        sub="${p%/ROADMAP.md}"
        [ -f "$sub/pyproject.toml" ] && continue
        head -1 "$p" | grep -qF '<!-- split-roadmap: see ROADMAP/ -->' || continue
        printf '%s\n' "$p"
        find "$sub/ROADMAP" -name '*.md' 2>/dev/null
    done 2>/dev/null

    # Dated research findings — factual records, not superseded intent
    find . -path '*/research/*.md' \
        -not -path './.claude/*' \
        -not -path './plans/archive/*' 2>/dev/null | sed 's|^\./||'

    # The one plan currently being worked
    find "$ACTIVE_PLAN" -name '*.md' 2>/dev/null
} | grep -vE '^(\.claude/worktrees/|plans/archive/|graphify-corpus/|graphify-out/)' \
  | sort -u \
  | while IFS= read -r f; do
        [ -f "$f" ] || continue
        # Drop the split POINTERS. The loops above list both a split document's
        # old filename and its ROADMAP/ directory, but the old filename is a
        # four-line redirect: indexing it would let a query return a pointer as
        # a source and leak "see ROADMAP/" into the graph's vocabulary. The
        # entry files it points at are already in the corpus. Root ROADMAP.md
        # is not a pointer and stays.
        #
        # roadmap-source.sh is the authority rather than a list of names, for
        # the same reason the commit gates defer to it: a new split document
        # needs no edit here. If the resolver is missing, the file is KEPT --
        # for a corpus, including something stale is the recoverable direction
        # and silently dropping content is the one this script exists to prevent.
        case "$f" in
            *ROADMAP.md|*BACKLOG.md|todo/todo.md|todo/backlog.md)
                if [ -f .claude/scripts/roadmap-source.sh ] \
                   && bash .claude/scripts/roadmap-source.sh --is-pointer "$f" >/dev/null 2>&1; then
                    continue
                fi
                ;;
        esac
        printf '%s\n' "$f"
    done
