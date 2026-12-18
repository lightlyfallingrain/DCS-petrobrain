# BL-B175 — session state / resume point

**Transient working file. Deleted at DoD.** Mode: non-agentic (`/non-agentic-workflow resume bl-b175-whisper-vocabulary`)

Branch: `feature/bl-b175-whisper-vocabulary` · worktree `../DCS-petrobrain-bl-b175-whisper-vocabulary` · base `main` at `1727a265` · tip: the commit that adds this file

| Segment | State | Outputs |
|---|---|---|
| 1 Goal/Arch/Plan align | done, waiting on U1/U2 | alignment.md (goal check + plan check), plan.md |
| 2 Implement/Debug + review | Stage 1 built (`66561cec`); **stopped at the Stage 1 bench gate** | audio-adapter/research/2026-12-18-tiered-prompt-bench.md |
| 3 Perf + security | not started | performance.md, security.md |
| 4 DoD + merge | not started | dod-check.md |

## Next action
Stage 1 bench gate failed U2 by one WRONG on bl17-stage3c (6 vs 5; +4 ok, -5 miss overall; see the
research note). Waiting on the user's choice (U3 below). Then: Stage 2 (body-layer sends modes),
Stage 3 (second pass), Reviewer.

## User decisions this session
- Q1/Q2/Q3 of the goal check: recommendations accepted ("continue"), 2026-12-18 — alignment.md "Answers".
- 2026-12-18, user: *"no letters in the existing recorded clips"*.
- U1, U2: *"U1 - ok / U2 - ok"* (2026-12-18). U1: user records `tests/fixtures/corpus/
  bl-b175-letters-phrases.txt` on Windows (instructions given), copies to the root's
  `audio-adapter/data/corpus/bl-b175-letters/`, and the Stage 4 bench runs on it.

## Open questions for the user
- U3 (from the Stage 1 gate): accept D_tiered despite one more WRONG, or fall back to keeping IRSA
  in pass 1 while it fits.

## Things a resuming session would otherwise get wrong
- **Tiers must not reorder the prompt.** The 2026-11-18 bench measured reordering as worse (an
  extra wrong command). Mode only decides what is cut.
- Corpora live in the **root** checkout, `audio-adapter/data/corpus/{raw,bl17-stage3c}` (git-ignored,
  absent from the worktree). Point the bench at the root path.
- Mode signal: `rules/gates.py` categories. Only `flight_control*` → `flying`; there are no
  seat-tagged commands yet (9K113 commands are legacy phrases), see the line added to `BL-B173.md`.
- No `--clip-log` flight has run yet, so there are no flight clips.
