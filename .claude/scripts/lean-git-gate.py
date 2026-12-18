#!/usr/bin/env python3
"""Experimental integration branch and staged instruction budgets."""
import json
import os
import shlex
import subprocess
import sys
from pathlib import Path

BASE = "experiment/lean-agents"
BUDGETS = {"CLAUDE.md": 500, "AGENTS.md": 350}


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
    paths = git(cwd, "diff", "--cached", "--name-only", "--diff-filter=ACMR", "-z")
    for path in paths.split("\0"):
        limit = budget(path)
        if limit is None:
            continue
        count = len(git(cwd, "show", ":" + path).split())
        if count > limit:
            return f"{path}: {count} words exceeds {limit}. Consolidate before committing."
    return None


def check(payload):
    command = payload.get("tool_input", {}).get("command", "")
    if "git" not in command:
        return None
    cwd = Path(payload.get("cwd") or os.getcwd())
    lexer = shlex.shlex(command, posix=True, punctuation_chars=";&|")
    lexer.whitespace_split = True
    lexer.commenters = ""
    segments = [[]]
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
        while len(args) >= 2 and args[0] == "-C":
            here = (here / args[1]).resolve()
            args = args[2:]
        if not args:
            continue
        op, rest = args[0], args[1:]
        if op == "push":
            if rest != ["origin", BASE] or git(here, "branch", "--show-current") != BASE:
                return f"Experimental profile: only git push origin {BASE} from that branch is allowed."
        if op in ("commit", "merge", "rebase", "cherry-pick"):
            branch = git(here, "branch", "--show-current")
            if branch in ("main", "master") or not branch and op == "merge":
                return f"Cannot {op} on {branch or 'detached HEAD'} in the experimental profile."
            if op == "commit":
                reason = check_commit(here, rest)
                if reason:
                    return reason
        if op in ("switch", "checkout") and any(a in ("-b", "-B", "-c", "-C", "--create", "--force-create") for a in rest):
            return "Create feature branches using git worktree add -b from the experimental baseline."
        if op in ("update-ref", "branch") and any(a in ("main", "master", "refs/heads/main", "refs/heads/master") for a in rest):
            if op == "update-ref" or any(a.startswith("-") and any(c in a for c in ("f", "D", "d", "m", "M")) for a in rest):
                return "Do not modify main/master refs from the experimental profile."
    return None


if __name__ == "__main__":
    try:
        reason = check(json.load(sys.stdin))
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        reason = f"Cannot verify experimental git operation: {exc}"
    if reason:
        print(json.dumps({"continue": False, "stopReason": reason}))
