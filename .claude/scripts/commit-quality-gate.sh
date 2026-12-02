#!/bin/bash
# Hook script: PreToolUse gate on `git commit`. Detects which subproject(s) the staged diff
# touches -- DISCOVERED from the filesystem, never a list written here; see the loop below -- and
# runs each touched subproject's own format/lint/type/test commands (per its own CLAUDE.md
# "Commands" section). Blocks the commit with combined output on any failure.
#
# This docstring named three subprojects out of six until 2026-09-27, forty lines above a comment
# recounting two prior audits of that exact defect. A reader trusts the docstring.
set -uo pipefail

# `cd "$CLAUDE_PROJECT_DIR" || exit 0` was the written form, and under `set -u` it never reached
# its own `|| exit 0`: an unset variable aborts the shell at expansion time, before the `||` is
# evaluated. The behaviour was still fail-open for a PreToolUse hook (a non-zero, non-2 exit is a
# non-blocking error), but by accident rather than by the stated mechanism. This is the pattern
# the sibling gates in this directory already use, and it also makes the script runnable by hand.
input=$(cat)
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

STAGED=$(git diff --cached --name-only)
FAIL=0
OUT=""

run() {
    local label="$1"; shift
    local this_out
    this_out=$("$@" 2>&1)
    local status=$?
    if [ $status -ne 0 ]; then
        FAIL=1
        OUT="$OUT

## $label — FAIL
$this_out"
    fi
}

# Run a check from INSIDE the subproject directory. Two defects made this
# necessary, both found and reproduced on 2026-09-27, and together they meant
# this gate could not pass on any commit that touched a subproject's code:
#
#   1. Bare `ruff`/`mypy`/`pytest` are not on PATH at all here (verified in both
#      an interactive and a login shell). Each subproject keeps its own .venv
#      (root CLAUDE.md, "Module independence"), so every check exited 127
#      "command not found" -> FAIL=1 -> commit blocked with noise instead of a
#      real result. `check`/SKILL.md and `dod-check` already resolve the
#      venv-qualified binary; this script and posttooluse-mypy.sh never got it.
#      Nobody noticed because the recent commits that exercised the gate touched
#      only .claude/, docs/ and todo/ -- paths that skip the loop entirely.
#   2. mypy's config discovery is CWD-only. Run from the repo root (no root-level
#      pyproject.toml exists) it silently loses `strict` and the CWD-relative
#      `mypy_path`. Reproduced on body-layer: `mypy body-layer/src` from the root
#      reports 6 phantom import-not-found errors, while `cd body-layer && mypy src`
#      reports "Success: no issues found in 52 source files".
#
# All six subprojects share the same config shape, so all six get the same
# treatment rather than body-layer being special-cased -- the reviewer's open
# question about whether the others were silently weaker is resolved by running
# every one of them the way its own CLAUDE.md documents.
run_in() {
    local sub="$1" label="$2"; shift 2
    local this_out
    this_out=$(cd "$sub" && "$@" 2>&1)
    local status=$?
    if [ $status -ne 0 ]; then
        FAIL=1
        OUT="$OUT

## $label — FAIL
$this_out"
    fi
}

# Resolve a tool to the subproject's own venv, falling back to PATH. Mirrors
# dod-check's resolve_tool.
resolve_tool() {
    local sub="$1" tool="$2"
    if [ -x "$sub/.venv/bin/$tool" ]; then
        printf '%s' "$PWD/$sub/.venv/bin/$tool"
    elif command -v "$tool" >/dev/null 2>&1; then
        printf '%s' "$tool"
    fi
}




# Every subproject with src/ and tests/ gets its own checks. DISCOVERED, NOT
# ENUMERATED -- and that distinction is the point. This script hardcoded one
# subproject until the 2026-09-10 integrity audit, which fixed it by hardcoding
# three; the 2026-09-21 audit then found audio-adapter/ and mission-interpreter/
# running zero checks on a commit that touched only them, while root CLAUDE.md
# claimed the gate enforced per-subproject verification. Enumerating five would
# have set up the same finding a year out. A new subproject is now covered the
# moment it has src/ and tests/, with nothing to remember.
#
# The candidate list comes from subprojects.sh --code, the repo's single answer to "which
# subprojects have code" (2026-12-02 audit, Tier 1 #5), so this gate and every skill/doc agree by
# construction. If the script is missing or fails, fall back to globbing every directory -- a
# broader list, never a narrower one, because the src/ + tests/ guard below filters it anyway.
SUBS=$("$(dirname "$0")/subprojects.sh" --code 2>/dev/null) || SUBS=""
[ -n "$SUBS" ] || SUBS=$(for d in */; do printf '%s\n' "${d%/}"; done)
for sub in $SUBS; do
    [ -d "$sub/src" ] && [ -d "$sub/tests" ] || continue
    printf '%s\n' "$STAGED" | grep -q "^$sub/" || continue
    # Docs-only for this subproject -> no code checks (user, 2026-11-16: skip code checks when only
    # .md files are staged). Markdown under $sub/config/ is NOT docs: body-layer's effector
    # sequences (config/sequences/**/*.md) are data the code parses and the tests validate.
    printf '%s\n' "$STAGED" | grep "^$sub/" | grep -v -E '\.md$' | grep -q . \
        || printf '%s\n' "$STAGED" | grep -q -E "^$sub/config/.*\.md$" \
        || continue

    RUFF=$(resolve_tool "$sub" ruff)
    MYPY=$(resolve_tool "$sub" mypy)
    PYTEST=$(resolve_tool "$sub" pytest)

    # A missing tool is reported as a missing tool, not as 127 noise attached to
    # whichever check happened to run first.
    MISSING=""
    [ -z "$RUFF" ] && MISSING="$MISSING ruff"
    [ -z "$MYPY" ] && MISSING="$MISSING mypy"
    [ -z "$PYTEST" ] && MISSING="$MISSING pytest"
    if [ -n "$MISSING" ]; then
        FAIL=1
        OUT="$OUT

## $sub toolchain — FAIL
Cannot run the quality gate for $sub: missing tool(s):$MISSING
Not found in $sub/.venv/bin/ and not on PATH. Provision the subproject venv
(cd $sub && python3 -m venv .venv && .venv/bin/pip install -e '.[dev]') or
activate it before committing."
        continue
    fi

    # Every check runs with the subproject as CWD (see run_in's comment).
    run_in "$sub" "$sub ruff format" "$RUFF" format --check src tests
    run_in "$sub" "$sub ruff check"  "$RUFF" check src tests
    run_in "$sub" "$sub mypy"        "$MYPY" src
    # Tests: smoke (collect everything) + the tests touching this commit's staged files, NOT the
    # full suite. User direction 2026-11-16: "not every commit needs a test run, definetely not a
    # complete test suite. Smoke test yes. Test on the files that were cahnged, yes." The full
    # suite is the Definition of Done's job. PETROBRAIN_FULL_TESTS=1 forces it here. Selection
    # logic lives in fast-tests.sh so the gate and the agents select the same way.
    # shellcheck disable=SC2046
    run "$sub tests (smoke + changed)" "$(dirname "$0")/fast-tests.sh" "$sub" \
        $(printf '%s\n' "$STAGED" | grep "^$sub/")
done

# Lua syntax (parse-only, Lua 5.1 = the version DCS embeds) for staged aircraft-layer Lua files.
STAGED_LUA=$(printf '%s\n' "$STAGED" | grep -E '^aircraft-layer/.*\.lua$' || true)
if [ -n "$STAGED_LUA" ]; then
    if command -v luac5.1 >/dev/null 2>&1; then
        while IFS= read -r f; do
            [ -f "$f" ] && run "aircraft-layer luac5.1 $f" luac5.1 -p "$f"
        done <<< "$STAGED_LUA"
    else
        FAIL=1
        OUT="$OUT

## aircraft-layer Lua syntax — FAIL
luac5.1 not installed; needed to syntax-check staged DCS Lua before commit. Install Lua 5.1
(WSL/Debian: sudo apt install lua5.1). Files: $STAGED_LUA"
    fi
fi


# Split entry documents (docs/DOC_CONVENTIONS.md): run the three convention gates when the commit
# touches a split directory or the tag vocabulary. The convention doc said these "run before
# committing a converted file" from the day it was written, while none of the three was wired to
# anything -- so a dangling [[ID]], an orphaned entry, an unlisted tag or a stale provenance block
# committed clean across 253 entry files and surfaced only when somebody clicked or grepped
# (review round 4, RF4-2). A stated mechanical guarantee that does not exist is worse than no
# guarantee, because it is relied on.
#
# Each gate scans the whole tree rather than only the staged paths, which is deliberate: an
# orphaned entry and a dangling link are both relational defects, so a staged-paths-only check
# would miss the half of each pair that did not change. Measured cost is under two seconds for
# all three over 253 entries, so there is nothing to buy by narrowing it.
#
# The staged-path condition exists so a commit touching none of these paths is completely
# unaffected -- this is a PreToolUse hook on every `git commit`, and a gate that fires on
# unrelated commits is a gate that gets bypassed. A missing or non-executable gate script is
# skipped rather than reported: this hook must stay fail-open on its own internal errors.
#
# **doc-provenance-gate.sh is DELIBERATELY NOT in this list, and that is a deviation from the
# round-4 instruction, taken on evidence the review did not have.** RF4-2 named all three gates,
# on RF4-9's stated premise that the provenance gate was "latent only because zero provenance
# blocks exist". That premise is false: 32 documents carry a real block today. Fixing RF4-9's
# hardcoded `audio-adapter/ROADMAP` -- widening discovery from 22 entries to 245 across all seven
# split directories -- means the generator now finds the cross-subproject citations it previously
# could not see, so **127 documents' blocks are now stale by regeneration.** Measured by
# counterfactual: with the pre-fix discovery the gate reports OK, rc=0; with the fix it names 127
# files. So wiring it here would refuse every commit that touches any ROADMAP/ path, repo-wide,
# until all 127 are regenerated -- and regenerating them is the Obsidian document-graph work,
# which is paused by user direction, and would add ~200 keyword-derived citations nobody has
# reviewed. A gate that refuses every roadmap commit is the "cries wolf, gets bypassed" failure
# this review itself warns about, and is strictly worse than the status quo.
#
# It remains correct, runnable standalone, and its RF4-9 fix is in place and proven. **Condition
# for adding it to this list: once the 127 blocks have been regenerated and reviewed** (one
# command, `.claude/scripts/doc-provenance-refresh.sh`, when the document-graph work unpauses) --
# at which point the gate passes and keeps them in step, which is what it is for.
if printf '%s\n' "$STAGED" | grep -qE '(^|/)ROADMAP/|^todo/(backlog|todo)/|^docs/TAGS\.md$'; then
    for gate in roadmap-entry-consistency-gate roadmap-tag-vocabulary-gate; do
        gate_path=".claude/scripts/$gate.sh"
        [ -x "$gate_path" ] || continue
        run "$gate" "$gate_path"
    done
fi

# Reject agent-memory files written under a subproject-relative path instead of repo-root
# .claude/agent-memory/ (recurring mistake — see feedback_agent_memory_path_recurrence.md).
STRAY_MEMORY=$(printf '%s\n' "$STAGED" | grep -E '^[^/]+/\.claude/agent-memory/' || true)
if [ -n "$STRAY_MEMORY" ]; then
    FAIL=1
    OUT="$OUT

## Stray agent-memory path — FAIL
Agent memory must live at repo-root .claude/agent-memory/<role>/, not a subproject-relative
path. Move these before committing:
$STRAY_MEMORY"
fi

# Warn (never block) when a role wrote an artifact but not its memory index. Four of eight roles
# independently reported this in the 2026-09-18 retro: the artifact gets written, the index that
# makes it findable next session does not. Debugger wrote no entry for a diagnosis that overturned
# the roadmap; investigator's entry still said "blocked on a 403" hours after the user resolved it;
# architect's ellipse-to-angular lesson lived only in plan prose; dod noted a recurring pattern in
# a dod-check and never indexed it.
MEM_WARN=""
check_memory() {
    local pattern="$1" role="$2" label="$3"
    if printf '%s\n' "$STAGED" | grep -qE "$pattern"; then
        if ! printf '%s\n' "$STAGED" | grep -q "^\.claude/agent-memory/$role/"; then
            MEM_WARN="$MEM_WARN
  - $label staged, but nothing under .claude/agent-memory/$role/"
        fi
    fi
}
check_memory '^plans/[^/]+/plan\.md$'           architect    "a plan"
check_memory '^plans/[^/]+/implementation\.md$' implementer  "an implementation log"
check_memory '^plans/[^/]+/review\.md$'         reviewer     "a review"
check_memory '^plans/[^/]+/debug\.md$'          debugger     "a debug report"
check_memory '^plans/[^/]+/dod-check\.md$'      dod          "a DoD check"
check_memory '^plans/[^/]+/alignment\.md$'      '[a-z]*-aligner' "an alignment check"
check_memory '/research/[0-9]{4}-[0-9]{2}-[0-9]{2}-.*\.md$' investigator "a research finding"

# Warn (never block) when a commit adds/modifies a plans/*/dod-check.md without also touching a
# roadmap ENTRY FILE (<subproject>/ROADMAP/<ID>.md, or root ROADMAP.md -- the repo's only unsplit
# roadmap) in the same commit. A write into a <subproject>/ROADMAP.md POINTER does not count; it
# changes nothing a reader or a `grep` will find, and accepting it was the hole the 2026-10-09
# integrity audit found in this check and in push-roadmap-gate.sh (finding 4). The pointer-aware
# decision is roadmap-source.sh's, not a regex's, so the two gates cannot drift apart and a tenth
# split document needs no edit here. This is the missing-roadmap-entry
# gap: it recurred three times, each time caught reactively by a reviewer noticing (cross-linked
# in reviewer memory as m10-junction-review and group-detectability-roadmap-lag) rather than
# mechanically. Warn rather than hard-block: DoD's own report commit legitimately lands *before*
# the merge commit that updates the roadmap in this project's normal sequencing (see root
# CLAUDE.md "Milestone Completion" and root ROADMAP.md "Keeping this current") -- a hard block
# here would misfire on that common, correct case and train people to bypass the gate, which is
# worse than the gap it's meant to close.
ROADMAP_RESOLVER="$REPO/.claude/scripts/roadmap-source.sh"
roadmap_entry_touched() {
    local path
    while read -r path; do
        [ -n "$path" ] || continue
        case "$path" in
            ROADMAP/*.md|*/ROADMAP/*.md) return 0 ;;
            ROADMAP.md|*/ROADMAP.md)
                [ -f "$path" ] || continue
                [ -x "$ROADMAP_RESOLVER" ] || return 0
                # --is-pointer exits 0 if it IS a pointer (so it does not count), 1 if it is not.
                "$ROADMAP_RESOLVER" --is-pointer "$path" >/dev/null 2>&1 || return 0
                ;;
        esac
    done
    return 1
}

ROADMAP_WARN=""
DOD_CHECK_FILES=$(printf '%s\n' "$STAGED" | grep -E '^plans/[^/]+/dod-check\.md$' || true)
if [ -n "$DOD_CHECK_FILES" ]; then
    if ! printf '%s\n' "$STAGED" | roadmap_entry_touched; then
        ROADMAP_WARN="
  - dod-check.md staged, but no roadmap entry file is touched in this commit. The entry is
    <subproject>/ROADMAP/<ID>.md (find the directory with
    '.claude/scripts/roadmap-source.sh --dir <subproject>/ROADMAP.md'); root ROADMAP.md also
    counts and is the only roadmap you edit directly. A <subproject>/ROADMAP.md pointer does
    not count. Staged dod-check:
$(printf '%s\n' "$DOD_CHECK_FILES" | sed 's/^/      /')"
    fi
fi

# Agent-memory index: APPEND, never rewrite. On 2026-09-20 one commit replaced
# the reviewer index's 27 entries with 1, leaving 73 memory files on disk and
# unreachable by the role that wrote them -- undetected for a day, and found
# only by an integrity audit. The files were never lost; only the index was.
# A memory nothing can reach is the most expensive loss in this system, since
# its whole purpose is to stop a later agent repeating a mistake.
SHRUNK_INDEX=""
for idx in $(printf '%s\n' "$STAGED" | grep -E '^\.claude/agent-memory/[^/]+/MEMORY\.md$' || true); do
    added=$(git diff --cached --numstat -- "$idx" | cut -f1)
    removed=$(git diff --cached --numstat -- "$idx" | cut -f2)
    [ -z "$added" ] && continue
    # A rewrite removes far more than it adds. Editing a hook removes ~1 line.
    if [ "$removed" -gt 3 ] && [ "$removed" -gt "$added" ]; then
        SHRUNK_INDEX="$SHRUNK_INDEX
  $idx (removed $removed lines, added $added)"
    fi
done
if [ -n "$SHRUNK_INDEX" ]; then
    FAIL=1
    OUT="$OUT

## agent-memory index shrank -- FAIL
$SHRUNK_INDEX

An agent-memory MEMORY.md is append-only. Removing more lines than it adds
means entries were dropped, and the memory files they point to become
unreachable while still sitting on disk.

If you meant to edit one hook, that removes one line and this will not fire.
If an entry is genuinely obsolete, delete its file in the same commit so the
index and the directory stay in step."
fi

# Skill layout: a skill must be .claude/skills/<name>/SKILL.md, never a flat
# .claude/skills/<name>.md, or Claude Code cannot discover it (invisible to
# /skills, not invokable, not loadable via the Skill tool). The PreToolUse
# hook catches Write/Edit; this catches everything else -- a heredoc, a mv, a
# script. 24 of this project's skills were flat and undiscoverable until
# 2026-09-21, and nobody noticed because the main loop read them as documents.
FLAT_SKILLS=$(printf '%s\n' "$STAGED" \
    | grep -E '^\.claude/skills/[^/]+\.md$' || true)
if [ -n "$FLAT_SKILLS" ]; then
    FAIL=1
    OUT="$OUT

## skill layout — FAIL
These are staged as flat files and would not be discoverable:
$(printf '%s\n' "$FLAT_SKILLS" | sed 's/^/  /')

Move each to .claude/skills/<name>/SKILL.md:
$(printf '%s\n' "$FLAT_SKILLS" | while IFS= read -r f; do
    n=$(basename "$f" .md)
    printf '  mkdir -p .claude/skills/%s && git mv %s .claude/skills/%s/SKILL.md\n' "$n" "$f" "$n"
done)"
fi

if [ $FAIL -ne 0 ]; then
    printf '{"continue":false,"stopReason":%s}' "$(printf '%s' "$OUT" | jq -Rs .)"
elif [ -n "$MEM_WARN" ] || [ -n "$ROADMAP_WARN" ]; then
    WARN_MSG=""
    if [ -n "$MEM_WARN" ]; then
        WARN_MSG="${WARN_MSG}Agent-memory index not updated:${MEM_WARN}

The artifact is committed either way -- this is a reminder, not a gate. Write the note only if the work taught something a future session would want retrieved; skip it for a typo fix."
    fi
    if [ -n "$ROADMAP_WARN" ]; then
        [ -n "$WARN_MSG" ] && WARN_MSG="${WARN_MSG}

"
        WARN_MSG="${WARN_MSG}Roadmap not updated alongside dod-check:${ROADMAP_WARN}

The commit proceeds either way -- this is a reminder, not a gate. If this dod-check is not yet
merged/complete, updating the roadmap in a later commit (e.g. at merge time) is expected and
fine; if the milestone this dod-check covers is actually done, update its own entry file under
<subproject>/ROADMAP/ now so it doesn't silently drift stale."
    fi
    printf '{"continue":true,"systemMessage":%s}' "$(printf '%s' "$WARN_MSG" | jq -Rs .)"
fi
# All touched subprojects clean (or nothing relevant staged): exit 0 silently, commit proceeds.
