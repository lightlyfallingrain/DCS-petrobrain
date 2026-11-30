---
name: git-checkout-dash-dash-reverts-worktree
description: never run `git checkout -- <file>` to "revert a scratch perturbation" to a real tracked file in a worktree -- it discards all uncommitted work on that file, not just the last edit
metadata:
  type: feedback
---

While building a counterfactual/perturbation check for a golden test (BL-B147, splitting
`law_update`), I perturbed the REAL tracked `flight_control.lua` in place (not a copy) to check
test sensitivity, then ran `git checkout -- flight_control.lua` to "revert the perturbation." Since
I had not yet committed the split itself, this reverted the file all the way back to HEAD — wiping
out ~2 hours of uncommitted mechanical-split work, which had to be fully redone from a saved
script.

**Why:** `git checkout -- <path>` restores from the index/HEAD, not from "whatever it looked like a
moment ago." It has no concept of "undo my last edit" — it undoes *every* uncommitted change to
that path, staged or not.

**How to apply:**
- Never perturb the real, uncommitted working file to test sensitivity/counterfactuals. Always
  perturb a `cp` of it (scratchpad, not the repo) and run the harness against that copy.
- Commit real, uncommitted work (even as a checkpoint commit) BEFORE doing anything exploratory
  that touches the same file, so a worst-case revert only costs `git reset`/checkout to that
  commit, not the whole session's work.
- If a revert is ever genuinely needed on a tracked file with real uncommitted work, `git status`
  and `git diff` first, and prefer `git stash push` (own worktree, tagged) or a WIP commit over
  `git checkout --`.

This mirrors the existing `feedback_verify_state_not_the_account_of_it.md` lesson (verify state, not
the account of it) but on the destructive-command side: a destructive git command run on a
"probably fine" assumption cost a full redo.
