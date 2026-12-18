# BL-B175 — session state / resume point

**Transient working file. Deleted at DoD.** Mode: non-agentic (`/non-agentic-workflow resume bl-b175-whisper-vocabulary`)

Branch: `feature/bl-b175-whisper-vocabulary` · worktree `../DCS-petrobrain-bl-b175-whisper-vocabulary` · base `main` at `1727a265` · tip: the commit that adds this file

| Segment | State | Outputs |
|---|---|---|
| 1 Goal/Arch/Plan align | done, waiting on U1/U2 | alignment.md (goal check + plan check), plan.md |
| 2 Implement/Debug + review | not started | implementation.md, review.md |
| 3 Perf + security | not started | performance.md, security.md |
| 4 DoD + merge | not started | dod-check.md |

## Next action
Get the user's answers to plan.md U1 (letter corpus) and U2 (bench threshold), record them under
"Decisions Requiring User Input" as `**Answered <date> (user, verbatim):**`, then Segment 2:
Implementer, Stage 1 (audio-adapter), ending in the Stage 1 bench gate.

## User decisions this session
- Q1/Q2/Q3 of the goal check: recommendations accepted ("continue"), 2026-12-18 — alignment.md "Answers".
- 2026-12-18, user: *"no letters in the existing recorded clips"* — E5 cannot be benched offline; U1 asks how to measure it.

## Open questions for the user
- U1, U2 (plan.md).

## Things a resuming session would otherwise get wrong
- **Tiers must not reorder the prompt.** The 2026-11-18 bench measured reordering as worse (an
  extra wrong command). Mode only decides what is cut.
- Corpora live in the **root** checkout, `audio-adapter/data/corpus/{raw,bl17-stage3c}` (git-ignored,
  absent from the worktree). Point the bench at the root path.
- Mode signal: `rules/gates.py` categories. Only `flight_control*` → `flying`; there are no
  seat-tagged commands yet (9K113 commands are legacy phrases), see the line added to `BL-B173.md`.
- No `--clip-log` flight has run yet, so there are no flight clips.
