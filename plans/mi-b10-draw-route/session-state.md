# mi-b10-draw-route — session state / resume point

**Transient working file. Deleted at DoD.** Mode: non-agentic (`/non-agentic-workflow resume mi-b10-draw-route`)

Branch: `feature/mi-b10-draw-route` · worktree `/Users/sg/Code/DCS-petrobrain-mi-b10` · base `main` at `b18b9222`

| Segment | State | Outputs |
|---|---|---|
| 1 Goal/Arch/Plan align | done (aligners skipped: no Petrovich behaviour) | plan.md |
| 2 Implement/Debug + review | not started | |
| 3 Perf + security | not started | |
| 4 DoD + merge | not started | |

## Next action
Get U1 (labels) and U2 (radius / line width) answers, record them in plan.md, then Implementer, Stage 1.

## User decisions this session
- Request verbatim in plan.md (2026-12-15).

## Open questions for the user
- U1, U2 in plan.md "Decisions".

## Things a resuming session would otherwise get wrong
- The viewer has **no CORS**: the browser cannot call its API; MI's server must (as MI-B10 says).
- Viewer API default `width_m` is 512 m — always pass one.
- Short key = first 12 hex of MI's 64-hex key; terrain = understanding theatre (same as Map tab).
- Reuse `_handle_post_send_waypoints`'s resolution via a shared helper, do not copy it.
