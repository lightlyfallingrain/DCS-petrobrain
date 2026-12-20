#!/usr/bin/env bash
# Refuse a graph rebuild whose corpus is not the curated file list.
#
# Why this exists: an unscoped rebuild once indexed 1182 files / ~1.56M words
# against a curated corpus of ~119 files -- roughly 14x the cost of an
# incremental refresh, every token an extraction subagent's.
#
# The failure is silent by construction: a too-wide corpus produces a bigger,
# apparently-richer graph, so there is nothing to notice unless something
# counts. This counts.
#
# Usage: .claude/scripts/graph-corpus-guard.sh <corpus-file> [max-files]
#
# NOT A HOOK, deliberately. Its siblings (roadmap-entry-consistency-gate.sh,
# roadmap-tag-vocabulary-gate.sh) are invoked by commit-quality-gate.sh because
# what they guard changes on every commit. The corpus does not: it changes only
# when a rebuild regenerates it, and the only caller that can be wrong about it
# is /graph-refresh, which runs this as a step
# (.claude/skills/graph-refresh/SKILL.md). A commit-time hook would have no
# corpus to check. If a rebuild ever starts happening outside that skill, wire
# it there.
#
# THE CEILING. Raise it deliberately, never in anticipation: re-measure by
# running graph-corpus-files.sh (do not estimate), and leave ~20% headroom over
# the measured count. Growth is not just new roadmap entries -- acceptance
# documents, todo items and docs/ all land in the corpus too, so it grows by
# weeks, not years. Any ceiling in this range is still far below the 1182-file
# failure this guard exists to catch.
set -euo pipefail

corpus="${1:-graphify-out/.corpus.txt}"
max="${2:-960}"

if [ ! -f "$corpus" ]; then
    echo "graph-corpus-guard: no corpus file at '$corpus'." >&2
    echo "  Generate it first: .claude/scripts/graph-corpus-files.sh > $corpus" >&2
    exit 1
fi

n=$(grep -c . "$corpus" || true)

if [ "$n" -eq 0 ]; then
    echo "graph-corpus-guard: corpus '$corpus' is empty. Refusing." >&2
    exit 1
fi

if [ "$n" -gt "$max" ]; then
    cat >&2 <<MSG
graph-corpus-guard: REFUSING — corpus has $n files, ceiling is $max.

A corpus this size means the rebuild is about to extract something other than
the curated file list. That is what happened on 2026-09-26: 1182 files, ~1.56M
words, ~14x the cost of an incremental refresh, and it was not noticed for a
day because a too-wide graph looks richer rather than wrong.

Check, in this order:
  1. Was '$corpus' produced by .claude/scripts/graph-corpus-files.sh?
     Anything else (a bare find, a directory walk, a glob) is not the corpus.
  2. Did graph-corpus-files.sh itself grow a rule that pulls in a tree?
     Its exclusions are the load-bearing part.
  3. If the corpus has genuinely grown and $n is correct, raise the ceiling
     deliberately by passing a second argument -- and say why in the commit.

Do not work around this by extracting the list in pieces. The ceiling is here
because the cost is an extraction subagent's tokens, per file, every time.
MSG
    exit 1
fi

echo "graph-corpus-guard: OK — $n files (ceiling $max)."
