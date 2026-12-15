# mi-b12-labels — session state / resume point

**Transient working file. Deleted at DoD.** Mode: non-agentic (`/non-agentic-workflow resume mi-b12-labels`)

Branch: `feature/mi-b12-labels` · worktree `/Users/sg/Code/DCS-petrobrain-mi-b12` · base `main` at `955e3a3a`

| Segment | State | Outputs |
|---|---|---|
| 1 Goal/Arch/Plan align | done (aligners skipped) | plan.md |
| 2 Implement/Debug + review | not started | |
| 3 Perf + security | not started | |
| 4 DoD + merge | not started | |

## Next action
Get U1 (size), U2 (ground text), U3 (no callsign) into plan.md, then Implementer, Stage 1.

## User decisions this session
- Request verbatim in plan.md (2026-12-15).

## Open questions for the user
- U1, U2, U3 in plan.md.

## Things a resuming session would otherwise get wrong
- Viewer text is left-aligned, vertically centred on the anchor; `.miz` y is east, so "beside" = +y.
- An off-chart label anchor refuses the whole sheet (422 off_chart).
- Root may be parked off `main` by the user: never switch it without asking.
- The user said "just merge" for MI-B13 (skipping perf/sec/DoD); ask again here, do not assume.
