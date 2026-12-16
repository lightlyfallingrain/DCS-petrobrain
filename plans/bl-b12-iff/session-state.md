# BL-B12 second batch — session state / resume point

**Transient working file. Deleted at DoD.** Mode: non-agentic (`/non-agentic-workflow resume feature/bl-b12-iff`)

DCS World video game add-on (Mi-24P), single-player; nothing here touches real hardware.

Branch: `feature/bl-b12-iff` · worktree `/Users/sg/Code/DCS-petrobrain-bl-b12-iff` · tip: see
`git log -1` (segment-3 commit on top of `97f1fc97`) · base `main` at `de443593` (first batch
merged as `84456a1c`).

| Segment | State | Outputs |
|---|---|---|
| 1 Goal/Arch/Plan align | done (first batch; plan covers Stages 3, 7, 8, 9) | alignment.md, plan.md |
| 2 Implement + review | done — Stages 7, 9, 8, 3 built; review rounds 6–7, APPROVED | implementation.md ("Second batch"), review.md |
| 3 Perf + security | **done, pending user decisions below** — perf APPROVED — MONITOR; security APPROVED, one low finding + three items passed to Reviewer | performance.md, security-review.md ("Second batch") |
| 4 DoD + merge | not started | dod-check.md (append), test card, roadmap |

## Next action
Ask the user (segment-3 boundary): (1) low finding — accept (A) or lock (C)? (2) the three
"Passed to Reviewer" items in `security-review.md` second batch — fix now (Implementer → Reviewer
round 8, inside segment 3) or file? Then segment 4 (DoD) when the user says so.

## User decisions this session
- 2026-12-16, *"Go ahead"* — start the second batch (Stages 3, 7, 8, 9) rather than fly first.

## Open questions for the user
- Contradiction line wording, a main-loop first cut: *"Check identification, truck 2 o'clock looks
  enemy."* (said once when Petrovich's own cue disagrees with the side the pilot set).
- Security low finding: free-text model call outside `RunManager`'s queue — (A) accept, recommended.
- Passed to Reviewer: group mates inherit `pilot_set`; "✓ read as" shown for a box refused as
  > 4000 chars; timeout reason says "model is not running".

## Things a resuming session would otherwise get wrong
- Free-text reference check: match with optional spaces between characters against the
  **unsquashed** note; squashing the whole note glued words and refused real references.
- Hostile is a flag, not a verdict: the update key stays `(verdict, strength)` (Q4).
- Worktree has no `.venv`: run body-layer/MI Python with the root's
  `/Users/sg/Code/DCS-petrobrain/<subproject>/.venv/bin/python` and `PYTHONPATH` from the
  subproject's `pyproject.toml`.
- After DoD: run `/command-map` (voice vocabulary gained `set_identification`) and `/graph-refresh`
  only if they spawn no agents in this mode; otherwise tell the user.
- Root is the user's, detached at `b21b533f`; merge via a disposable worktree as in the first batch.
