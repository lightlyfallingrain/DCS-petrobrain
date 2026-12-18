# BL-B175 — session state / resume point

**Transient working file. Deleted at DoD.** Mode: non-agentic (`/non-agentic-workflow resume bl-b175-whisper-vocabulary`)

Branch: `feature/bl-b175-whisper-vocabulary` · worktree `../DCS-petrobrain-bl-b175-whisper-vocabulary` · base `main` at `1727a265` · tip: the commit that adds this file

| Segment | State | Outputs |
|---|---|---|
| 1 Goal/Arch/Plan align | done, waiting on U1/U2 | alignment.md (goal check + plan check), plan.md |
| 2 Implement/Debug + review | **done**: Stages 1-3 built, benched, self-reviewed APPROVED | implementation.md, review.md, research/2026-12-18-tiered-prompt-bench.md |
| 3 Perf + security | not started (next, once for the Stage 1-3 batch) | performance.md, security.md |
| 4 DoD + merge | not started | dod-check.md |

## Next action
Segment 3: Performance Reviewer (`.claude/agents/performance-reviewer.md`) then Security deep
analysis (`.claude/agents/security.md`, Mode 2) over `git diff main...HEAD`. Hand to Security: the
unbounded `unknown_modes_seen` set (review.md). Stage 4 (letter bench) waits on the user's
recording (U1) and gets its own pass.

## User decisions this session
- Q1/Q2/Q3 of the goal check: recommendations accepted ("continue"), 2026-12-18 — alignment.md "Answers".
- 2026-12-18, user: *"no letters in the existing recorded clips"*.
- U1, U2: *"U1 - ok / U2 - ok"* (2026-12-18). U1: user records `tests/fixtures/corpus/
  bl-b175-letters-phrases.txt` on Windows (instructions given), copies to the root's
  `audio-adapter/data/corpus/bl-b175-letters/`, and the Stage 4 bench runs on it.

- U3: *"A"* (2026-12-18) — keep the tiered prompt despite +1 WRONG; false-accepts filed as AA-B9.

## Open questions for the user
None.

## Things a resuming session would otherwise get wrong
- **Tiers must not reorder the prompt.** The 2026-11-18 bench measured reordering as worse (an
  extra wrong command). Mode only decides what is cut.
- Corpora live in the **root** checkout, `audio-adapter/data/corpus/{raw,bl17-stage3c}` (git-ignored,
  absent from the worktree). Point the bench at the root path.
- Mode signal: `rules/gates.py` categories. Only `flight_control*` → `flying`; there are no
  seat-tagged commands yet (9K113 commands are legacy phrases), see the line added to `BL-B173.md`.
- No `--clip-log` flight has run yet, so there are no flight clips.
- `main` moved on (BL-B172 merged) after the branch base; `git merge-tree` showed no conflicts.
  Review used the merge-base diff (`main...HEAD`), and so must perf and security; DoD runs the full
  suite on the branch.
- Bench rules JSON: session scratchpad `rules.json` (gone after a reboot). Regenerate with the
  command in `tools/phrase_bench.py`'s docstring (add `../dcs-coords/src` to PYTHONPATH).
