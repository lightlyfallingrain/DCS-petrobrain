# mi-b13-draw-allied — session state / resume point

**Transient working file. Deleted at DoD.** Mode: non-agentic (`/non-agentic-workflow resume mi-b13-draw-allied`)

Branch: `feature/mi-b13-draw-allied` · worktree `/Users/sg/Code/DCS-petrobrain-mi-b13` · base `main` at `914bf6d4`

| Segment | State | Outputs |
|---|---|---|
| 1 Goal/Arch/Plan align | done (aligners skipped: no Petrovich behaviour) | plan.md |
| 2 Implement/Debug + review | done, APPROVED (self-review) | implementation.md, review.md |
| 3 Perf + security | not started | |
| 4 DoD + merge | not started | |

## Next action
Segment 3: Performance Reviewer → performance.md, Security (Mode 2) → security-review.md.

## User decisions this session
- Request verbatim in plan.md (2026-12-15).
- U1 one button, both layers, empty layer skipped; U2 lines only, single-point flight skipped; U3 neutral/unknown side → black.

## Open questions for the user
- None.

## Things a resuming session would otherwise get wrong
- Coordinates are NOT in the page JSON: read `briefing_facts.value` from the stored understanding
  (`store.load_understanding`), server-side; filter `relevant == True` to match what the page lists.
- Viewer palette is red/blue/black only; `side` may be `"neutrals"` or `null`.
- Viewer refuses publishing an empty sheet (`409 no_marks`): skip empty layers, do not create them.
- FPL (`draw_route`) behaviour must stay unchanged when generalising the sender.
- Pull `main` before merging: other sessions push chart-fit work to `origin/main` often.
