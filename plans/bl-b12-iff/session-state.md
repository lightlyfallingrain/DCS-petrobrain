# BL-B12 second batch — session state / resume point

**Transient working file. Deleted at DoD.** Mode: non-agentic (`/non-agentic-workflow resume feature/bl-b12-iff`)

DCS World video game add-on (Mi-24P), single-player; nothing here touches real hardware.

Branch: `feature/bl-b12-iff` · worktree `/Users/sg/Code/DCS-petrobrain-bl-b12-iff` · tip: see
`git log -1` · base `main` at `de443593` (first batch merged as `84456a1c`).

| Segment | State | Outputs |
|---|---|---|
| 1 Goal/Arch/Plan align | **reopened for Amendment 3** (perceived IFF) — plan amended, diagrams published for user review; Plan Aligner not yet run | explore-notes.md rounds 9–11, plan.md "Amendment 3", artifact https://claude.ai/artifact/7EbFk4tKtb41C1h1RUGcEk (throwaway) |
| 2 Implement + review | Stages 7, 9, 8, 3 done and APPROVED; **Stages 10, 11, 12 not started** | implementation.md ("Second batch"), review.md |
| 3 Perf + security | done for Stages 3/7/8/9 — **re-run after Stages 10–12** (one batch) | performance.md, security-review.md ("Second batch") |
| 4 DoD + merge | not started | dod-check.md (append), test card, roadmap |

## Next action
Wait for the user's review of the Amendment 3 diagrams and U16/U17. Then: record answers in
plan.md (`**Answered <date> (user, verbatim):**`), run **Plan Aligner** (append to alignment.md,
whole-plan check — Amendment 3 interacts with Stages 5–9), stop at the segment-1 boundary. Then
segment 2: Stages 10, 11, 12 → Reviewer; then segment 3 again over 3/7/8/9/10/11/12.

## User decisions this session
- 2026-12-16, *"Go ahead"* — second batch (Stages 3, 7, 8, 9) before flying.
- 2026-12-16, rounds 9–11 (verbatim in explore-notes.md): every IFF verdict perceived (look by eyes
  or optics), hostile = firing at us / at friendlies (only "at us" observable), never spoken (firing
  report only), sticks and goes to mission memory as hostile; built on this branch.

## Open questions for the user
- U16 (contradiction line when a pilot-friendly unit fires at us) — recommend keep.
- U17 (pilot side vs hostile) — recommend pilot wins, hostile kept underneath.
- Contradiction line wording (first cut): *"Check identification, truck 2 o'clock looks enemy."*
- Security low finding (free-text model call outside `RunManager`'s queue) — recommend (A) accept.
- Passed to Reviewer: group mates inherit `pilot_set` (now folded into Stage 10); "✓ read as" shown
  for a box refused as > 4000 chars; timeout reason says "model is not running" — fix or file?

## Things a resuming session would otherwise get wrong
- Free-text reference check: match with optional spaces between characters against the
  **unsquashed** note; squashing the whole note glued words and refused real references.
- Hostile is a flag, not a verdict: the update key stays `(verdict, strength)` (Q4).
- "Firing at friendlies" is not observable: the collector resolves a shot's target only as
  ownship-or-not (`perception/emitters.py`).
- Worktree has no `.venv`: run body-layer/MI Python with the root's
  `/Users/sg/Code/DCS-petrobrain/<subproject>/.venv/bin/python` and `PYTHONPATH` from the
  subproject's `pyproject.toml`.
- After DoD: run `/command-map` (voice vocabulary gained `set_identification`) and `/graph-refresh`
  only if they spawn no agents in this mode; otherwise tell the user.
- Root is the user's, detached at `b21b533f`; merge via a disposable worktree as in the first batch.
