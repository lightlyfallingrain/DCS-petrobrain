---
name: merge
description: Merge a feature branch to main via a disposable worktree, verify, push, clean up
type: user-invocable
---

Merge a feature branch into main. Usage: `/merge <branch-name>` or `/merge feature/<branch-name>`.

If no branch name is given, use the current branch (confirm with the user if ambiguous).

**First decide: is the branch being merged the one already checked out in the main working
directory?**

- **Yes — it's the active branch this session has been working on.** Merge in place, no worktree:
  `git checkout main`, `git merge --no-ff <branch>`, verify, `git push origin main`. A worktree
  here is redundant — the main working directory ends up on `main` afterward either way, so
  routing through a second checkout just to land back where `git checkout main` would put you
  directly adds a step for no benefit. (User decision, 2026-09-10.)
- **No — merging some other branch while the main working directory is on a different branch (or
  something else may be active in it).** Use the disposable-worktree path below.
  **Why a worktree in this case, not `git checkout main` in the current directory:** switching
  branches in-place would disturb whatever branch the session is mid-task on, and would race
  anything else operating in that checkout. A disposable worktree lets the merge happen without
  touching the current checkout at all. `AGENTS.md`'s "Where work happens" section states who owns
  the root and where agents run — read it there, because that division has been inverted twice and
  the reasoning here depends on it.

  **Revised 2026-10-09, and it changes this skill's main path: a disposable worktree cannot check
  out `main` when the repo root already has it, which it now normally does.** Tested, not assumed:

  ```
  $ git worktree add <path> main
  fatal: 'main' is already used by worktree at '/Users/sg/Code/DCS-petrobrain'
  $ git fetch . HEAD:main          # the other obvious workaround
  fatal: refusing to fetch into branch 'refs/heads/main' checked out at '/…/DCS-petrobrain'
  ```

  **So the merge runs in the root:** `git -C <root> merge --no-ff <branch> -m "<message>"`, with the
  root on `main` and `git -C <root> status --short` empty — the "In-place merge" path below, which is
  now the normal one. (`--no-ff`, as always here; `--ff-only` belongs to agent harvests, not merges.) It moves `main` forward without changing which
  branch the root has checked out, so it does not take the root away from the user — the one defined
  exception to rule 3. **If their tree is dirty, stop and ask**; they may have an input document in
  progress, which is exactly what the root is for. A disposable worktree is still right for any
  merge whose *target* is not checked out anywhere.

## In-place merge (active branch == branch being merged)

1. `git status --short` — should be clean (the branch should already have all its work committed;
   if not, stop and say so rather than merging incomplete work).
2. `git checkout main && git pull --ff-only`.
3. `git merge --no-ff <branch> -m "<message>"` — never `--squash`, never rebase main. Write a real
   merge commit message summarizing what the branch did and citing its DoD report, matching this
   project's commit-message conventions (see root CLAUDE.md/AGENTS.md).
4. **On conflict:** resolve by hand, preserving both sides' intent where the resolution is
   clear-cut; do not silently drop either side's work. If genuinely ambiguous, stop and describe it
   to the user rather than guessing.
5. **Verify the merged tree — once, not twice.** If the merged tree is identical to the tree DoD
   just tested (`git diff --stat <DoD-tested sha> HEAD` empty), DoD's full run stands; do not
   re-run it (user, 2026-11-16: *"the merge does not need another full suite since it just ran"*).
   If `main` moved since DoD, the merge itself can introduce breakage neither side's tests caught,
   so run format/lint/type plus `.claude/scripts/fast-tests.sh <subproject>` over the files the
   merge brought in from `main`, for each affected subproject.
6. **Update the roadmap before pushing — and resolve the path before writing to it.** The merged
   branch's subproject roadmap is the source of truth for milestone status;
   `.claude/scripts/subprojects.sh --roadmaps` names every subproject that has one, so take it from
   there rather than from a list here. **Then run `.claude/scripts/roadmap-source.sh <that path>`**: every
   subproject's `ROADMAP.md` is now a four-line pointer, and the milestone's real entry is one file
   per entry under `<subproject>/ROADMAP/`. The resolver prints the index, `--dir` the directory,
   and passes a non-pointer through unchanged, so running it is never wrong.

   **Writing the done-entry into the pointer is the failure this step exists to prevent, happening
   with every gate green.** The merge hash lands in a file nothing reads, the real entry stays open,
   `roadmap-toc.sh` and `grep '#status/done'` still report it open, and `push-roadmap-gate.sh` is
   satisfied because *a* `ROADMAP.md` was touched. So: mark the milestone done/merged (status,
   branch, merge commit hash) **on its own entry file**, fix any stale entry the merge makes wrong
   (e.g. a sibling item that said "pending merge" or a blocked item this merge unblocks), and
   **update that subproject's row in root `ROADMAP.md`'s status table on every merge that changes a
   milestone's status** — not only when "the phase changed", a judgement call that left the
   body-layer row six weeks stale (2026-12-02 audit). The row has one fixed shape, *phase · last
   milestone done (date) · next · index link*, so the update is one line; narrative belongs on the
   entry file. `push-roadmap-gate.sh` blocks a push that flips a milestone to `#status/done`
   without touching root `ROADMAP.md`. Root `ROADMAP.md` is not split and is edited directly. Only touch `todo/todo/` / `todo/backlog/` if
   the branch also affects a cross-cutting/unscoped item there (`todo/todo.md` and
   `todo/backlog.md` are pointers too). Commit this (a separate commit from the merge
   commit is fine — do not amend the merge commit). A merge is not finished until the roadmap
   reflects it, and it must go out in the *same push* as the merge itself, not a later,
   easy-to-forget follow-up.

   **Then run `python3 .claude/scripts/command-map-check.py`.** Exit 1 means the merge changed the
   spoken vocabulary and the pilot's command map is behind: run `/command-map`, commit the page with
   the roadmap commit, and republish after the push (user direction 2026-10-21, *"keep the command
   map updated automatically"*). Like the roadmap, never a reason to hold the merge — if the redraw
   cannot happen now, say "command map stale" in the report.
7. `git push origin main`.
8. `git branch -d <branch>` if the user wants the local branch cleaned up (ask, or infer from
   context — don't delete without at least implicit consent).
9. Show the user the updated relevant section of the roadmap.

## Worktree merge (any other case)

1. Confirm the full branch name — prefix `feature/` if the user omitted it.
2. `ListAgents` — if anything is still running in this session, prefer waiting or proceeding via
   the worktree anyway (the worktree itself never races, since it's a separate directory); just
   don't `git checkout` anything in the *current* directory while agents are active.
3. `git status --short` on the current checkout — not touched by this path, but worth confirming
   nothing there is about to be lost by an unrelated later step.
4. `git fetch origin main`.
5. `git worktree add ../<repo-name>-merge-<short-branch-name> main` — a fresh worktree on latest main.
6. In that worktree: `git merge --no-ff feature/<name> -m "<message>"` — same commit-message rules
   as above.
7. **On conflict:** same as above.
8. Run the affected subproject(s)' full verification suite **inside the worktree** before finalizing.
9. `git commit` (if the merge didn't auto-commit, e.g. after manual conflict resolution).
10. **Update the roadmap before pushing, inside the same worktree.** Same as step 6 above, including
    the part that matters most: resolve the path with `.claude/scripts/roadmap-source.sh` before
    writing, because `<subproject>/ROADMAP.md` is a four-line pointer and the milestone's entry is
    its own file under `<subproject>/ROADMAP/`. Mark the milestone done/merged (status, branch,
    merge commit hash) on that entry file, fix any stale entry the merge makes wrong, and
    update the subproject's one-line row in root `ROADMAP.md`'s status table on every milestone
    status change (step 6; root `ROADMAP.md` is not split). Only touch `todo/backlog/` if the branch also affects a
    cross-cutting/unscoped item there. Commit
    this (separate commit from the merge commit is fine). A merge is not finished until the
    roadmap reflects it, and it must go out in the *same push* as the merge — not a later,
    easy-to-forget follow-up. Then the command-map check, as in step 6.
11. `git push origin main`.
12. `git worktree remove ../<repo-name>-merge-<short-branch-name>`.
13. `git branch -d feature/<name>` if the user wants the local branch cleaned up.
14. Show the user the updated relevant section of the roadmap.

Rules:
- Never force-push main.
- Never rebase main onto a feature branch or vice versa — always a `--no-ff` merge commit, so the
  branch's own commit history (stages, review passes, DoD) stays intact and readable in `git log`.
- After a successful merge, ask the user what to work on next rather than assuming.
