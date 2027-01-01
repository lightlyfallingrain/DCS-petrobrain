#!/usr/bin/env python3
"""Main branch integration and staged instruction budgets."""
import json
import os
import re
import shlex
import subprocess
import sys
from pathlib import Path

BASE = "main"
MEMORY = ".claude/agent-memory/"
MEMORY_MAX_FILES = 8
MEMORY_MAX_WORDS = 500
MEMORY_NOTE_MAX_WORDS = 80
BUDGETS = {"CLAUDE.md": 500, "AGENTS.md": 350}

# Match a standalone simple command or a cat write with one quoted heredoc.
LITERAL_HEREDOC = re.compile(
    r"^(?P<command>[ \t]*(?:cat[ \t]+>[ \t]*[\w./-]+"
    r"|[\w./-]+(?:[ \t]+[\w./-]+)*))"
    r"[ \t]+<<(?P<tabs>-?)[ \t]*(?P<quote>['\"])(?P<end>[A-Za-z0-9_]+)"
    r"(?P=quote)[ \t]*\n",
    re.ASCII | re.MULTILINE,
)


def literal_heredoc_command_lines(command):
    match = LITERAL_HEREDOC.search(command)
    if match is None:
        return None
    prefix = command[:match.start()]
    if prefix.endswith("\\\n"):
        return None
    if prefix:
        # A complete Bash prefix rules out starts inside an open quote,
        # compound command or previous heredoc. Syntax checking runs no
        # commands. Even a warning (such as an unfinished heredoc) matters.
        parsed = subprocess.run(
            ["/bin/bash", "--noprofile", "--norc", "-n"],
            input=prefix, text=True, capture_output=True, env={},
        )
        if parsed.returncode or parsed.stderr:
            return None
    body = command[match.end():]
    terminator = re.search(
        r"^" + (r"\t*" if match["tabs"] else "") + re.escape(match["end"]) + r"(?:\n|\Z)",
        body,
        re.MULTILINE,
    )
    if terminator is None:
        raise ValueError("Unterminated quoted heredoc")
    return (
        prefix + match["command"] + "\n" + body[terminator.end():]
    ).split("\n")


def plan_budget(path):
    if not path.startswith("plans/") or not path.endswith(".md") or path == "plans/README.md":
        return None
    name = Path(path).stem
    if name.startswith("plan"):
        return 1500
    if name.startswith(("alignment", "implementation", "review", "risk-review", "dod", "performance", "security", "explore-notes")):
        return 500
    return 800


def budget(path):
    if path in BUDGETS:
        return BUDGETS[path]
    if path.startswith(".claude/agents/") and path.endswith(".md"):
        return 250
    if path.endswith("/CLAUDE.md"):
        return 350
    if path.startswith(".claude/skills/") and path.endswith("/SKILL.md"):
        if path.split("/")[2] in {"explore", "new-feature", "merge", "harvest-agent-commit", "dod-check", "done", "retro", "integrity-audit", "plan-summary", "non-agentic-workflow", "extract-feature-diff"}:
            return 350
    return None


def git(cwd, *args):
    return subprocess.check_output(
        ["git", "-C", str(cwd), *args], stderr=subprocess.DEVNULL
    ).decode(errors="replace").strip()


def check_commit(cwd, args):
    # Restrict commits to the staged index; pathspec commits and -a bypass it.
    skip_value = False
    for arg in args:
        if skip_value:
            skip_value = False
            continue
        if arg in ("-m", "--message", "-F", "--file"):
            skip_value = True
            continue
        if arg.startswith(("--message=", "--file=")):
            continue
        if arg in ("--amend", "--no-edit", "--allow-empty", "--signoff", "-s"):
            continue
        return "Use staged git commit -m <message> (or --amend --no-edit); no pathspec or -a commits."
    cwd = git(cwd, "rev-parse", "--show-toplevel")
    paths = git(cwd, "diff", "--cached", "--name-only", "--diff-filter=ACMR", "-z")
    for path in paths.split("\0"):
        limit = budget(path)
        if limit is None:
            plimit = plan_budget(path)
            if plimit is None:
                continue
            staged = git(cwd, "show", ":" + path)
            count = len(staged.split())
            if count <= plimit:
                continue
            # Existing oversized documents can shrink without losing accepted decisions.
            try:
                old_count = len(git(cwd, "show", "HEAD:" + path).split())
            except subprocess.CalledProcessError:
                old_count = 0
            if old_count > plimit and count < old_count:
                continue
            # A user-approved exception records the reason, not a generic opt-out.
            if any(line.startswith("Budget exception (user approved): ") and len(line.split()) >= 7 for line in staged.splitlines()[:12]):
                continue
            return f"{path}: {count} words exceeds {plimit}. Consolidate or obtain explicit user approval."
        count = len(git(cwd, "show", ":" + path).split())
        if count > limit:
            return f"{path}: {count} words exceeds {limit}. Consolidate before committing."
    # Examine the complete resulting staged memory store, not merely new notes.
    paths = [p for p in git(cwd, "ls-files", "-z", "--", MEMORY).split("\0") if p]
    if len(paths) > MEMORY_MAX_FILES:
        return f"Agent memory has {len(paths)} files; maximum {MEMORY_MAX_FILES}. Consolidate."
    total = 0
    for path in paths:
        if not path.endswith(".md"):
            return f"Unexpected memory artifact: {path}. Retain only curated Markdown notes."
        count = len(git(cwd, "show", ":" + path).split())
        if count > MEMORY_NOTE_MAX_WORDS:
            return f"{path}: {count} words exceeds {MEMORY_NOTE_MAX_WORDS}. Consolidate."
        total += count
    if total > MEMORY_MAX_WORDS:
        return f"Agent memory has {total} words; maximum {MEMORY_MAX_WORDS}. Consolidate."
    return None


def check(payload):
    command = payload.get("tool_input", {}).get("command", "")
    if "git" not in command:
        return None
    cwd = Path(payload.get("cwd") or os.getcwd())
    segments = []
    for line in literal_heredoc_command_lines(command) or [command]:
        # The recognized heredoc form uses standalone command lines. Lex each
        # independently so a preceding Git query cannot hide a later commit.
        lexer = shlex.shlex(line, posix=True, punctuation_chars=";&|")
        lexer.whitespace_split = True
        lexer.commenters = ""
        segments.append([])
        for token in lexer:
            if token and all(c in ";&|" for c in token):
                segments.append([])
            else:
                segments[-1].append(token)
    for words in segments:
        if not words:
            continue
        if words[0] == "cd" and len(words) >= 2:
            cwd = (cwd / words[1]).resolve()
            continue
        if Path(words[0]).name != "git":
            continue
        args = words[1:]
        here = cwd
        while args:
            if len(args) >= 2 and args[0] in ("-C", "-c"):
                if args[0] == "-C":
                    here = (here / args[1]).resolve()
                args = args[2:]
            elif args[0] in ("--no-pager", "--paginate", "-p", "-P", "--no-optional-locks"):
                args = args[1:]
            elif args[0].startswith(("--git-dir", "--work-tree", "--namespace", "--config-env")):
                return "Use git -C <worktree>; repository-overriding flags are not supported by the lean gate."
            else:
                break
        if not args:
            continue
        op, rest = args[0], args[1:]
        if op == "push":
            if rest != ["origin", BASE] or git(here, "branch", "--show-current") != BASE:
                return f"Only git push origin {BASE} from that branch is allowed."
        if op in ("commit", "merge", "rebase", "cherry-pick", "reset", "revert"):
            branch = git(here, "branch", "--show-current")
            if (
                not branch
                or branch in ("master", "experiment/lean-agents")
                or (branch == BASE and op in ("reset", "rebase"))
            ):
                return f"Cannot {op} on {branch or 'detached HEAD'} under the integration workflow."
            if op == "commit":
                reason = check_commit(here, rest)
                if reason:
                    return reason
        if op == "worktree" and rest and rest[0] == "add":
            if "-B" in rest or "--force" in rest or "-f" in rest:
                return "Create worktrees without force or resetting a branch."
            if "-b" in rest:
                try:
                    start_ref = git(
                        here, "rev-parse", "--symbolic-full-name", "--verify",
                        "--end-of-options", rest[-1],
                    )
                except subprocess.CalledProcessError:
                    start_ref = ""
                if not start_ref.startswith(("refs/heads/", "refs/remotes/")):
                    return "Specify an existing branch as the worktree start point."
        if op in ("switch", "checkout") and any(a in ("-b", "-B", "-c", "-C", "--create", "--force-create") for a in rest):
            return "Create feature branches using git worktree add -b <branch> <path> <start-branch>."
        if op in ("update-ref", "branch") and any(a in ("main", "master", "refs/heads/main", "refs/heads/master", "experiment/lean-agents", "refs/heads/experiment/lean-agents") for a in rest):
            if op == "update-ref" or any(a.startswith("-") and any(c in a for c in ("f", "D", "d", "m", "M")) for a in rest):
                return "Do not rewrite or delete protected branch refs."
    return None


if __name__ == "__main__":
    try:
        reason = check(json.load(sys.stdin))
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        reason = f"Cannot verify Git operation: {exc}"
    if reason:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": reason}}))
