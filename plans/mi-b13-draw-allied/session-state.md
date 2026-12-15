# mi-b13-draw-allied — session state / resume point

**Transient working file. Deleted at DoD.** Mode: non-agentic (`/non-agentic-workflow resume mi-b13-draw-allied`)

Branch: `feature/mi-b13-draw-allied` · worktree `/Users/sg/Code/DCS-petrobrain-mi-b13` · base `main` at `914bf6d4`

| Segment | State | Outputs |
|---|---|---|
| 1 Goal/Arch/Plan align | done (aligners skipped: no Petrovich behaviour) | plan.md |
| 2 Implement/Debug + review | not started | |
| 3 Perf + security | not started | |
| 4 DoD + merge | not started | |

## Next action
Get U1 (one button / two), U2 (line only), U3 (neutral side) answers into plan.md, then Implementer, Stage 1.

## User decisions this session
- Request verbatim in plan.md (2026-12-15).

## Open questions for the user
- U1, U2, U3 in plan.md "Decisions".

## Things a resuming session would otherwise get wrong
- Coordinates are NOT in the page JSON: read `briefing_facts.value` from the stored understanding
  (`store.load_understanding`), server-side; filter `relevant == True` to match what the page lists.
- Viewer palette is red/blue/black only; `side` may be `"neutrals"` or `null`.
- Viewer refuses publishing an empty sheet (`409 no_marks`): skip empty layers, do not create them.
- FPL (`draw_route`) behaviour must stay unchanged when generalising the sender.
- Pull `main` before merging: other sessions push chart-fit work to `origin/main` often.
