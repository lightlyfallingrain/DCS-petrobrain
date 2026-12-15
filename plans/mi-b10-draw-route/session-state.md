# mi-b10-draw-route — session state / resume point

**Transient working file. Deleted at DoD.** Mode: non-agentic (`/non-agentic-workflow resume mi-b10-draw-route`)

Branch: `feature/mi-b10-draw-route` · worktree `/Users/sg/Code/DCS-petrobrain-mi-b10` · base `main` at `b18b9222`

| Segment | State | Outputs |
|---|---|---|
| 1 Goal/Arch/Plan align | done (aligners skipped: no Petrovich behaviour) | plan.md |
| 2 Implement/Debug + review | done, APPROVED (self-review) | implementation.md, review.md |
| 3 Perf + security | not started | |
| 4 DoD + merge | not started | |

## Next action
Segment 3: Performance Reviewer → performance.md, Security (Mode 2) → security.md, over the Stage 1 batch.

## User decisions this session
- Request verbatim in plan.md (2026-12-15).
- U1 "later" (no WP labels now); U2 "use 300 m" (radius 300 m; line width 64 m first cut).

## Open questions for the user
- None.

## Things a resuming session would otherwise get wrong
- The viewer has **no CORS**: the browser cannot call its API; MI's server must (as MI-B10 says).
- Viewer API default `width_m` is 512 m — always pass one.
- Short key = first 12 hex of MI's 64-hex key; terrain = understanding theatre (same as Map tab).
- Reuse `_handle_post_send_waypoints`'s resolution via a shared helper, do not copy it.
