# BL-B169 sight on mark — session state / resume point

**Transient working file. Deleted at DoD.** Mode: non-agentic (`/non-agentic-workflow resume bl-b169-sight-on-mark`)

Video game add-on context: Petrobrain is a hobby add-on for the DCS World flight-simulation video
game; nothing here touches real hardware.

Branch: `feature/bl-b169-sight-on-mark` · worktree `/Users/sg/Code/DCS-petrobrain-bl-b169` · tip: see
`git log -1` (the segment-1 commit) · base `main` at `aa1b3da6`

| Segment | State | Outputs |
|---|---|---|
| 1 Goal/Arch/Plan align | done — waiting on U1–U3 | alignment.md (goal check ALIGNED; plan check CONCERNS → ALIGNED after Amendment 1), plan.md (D1–D10) |
| 2 Implement/Debug + review | not started | implementation.md, review.md |
| 3 Perf + security | not started | performance.md, security.md |
| 4 DoD + merge | not started | dod-check.md |

## Next action
Record the user's answers to U1–U3 at the top of `plan.md`'s "Decisions requiring user input"
(`**Answered <date> (user, verbatim):**`), then segment 2: Implementer, Stage 1 (console + actions +
D10), then Stage 2 (marks.lua), Reviewer loop.

## User decisions this session
- (none yet — U1–U3 asked at the segment-1 boundary, 2026-12-17)

## Open questions for the user
- U1 — existing "look" → "need observ, confirm" path also waits for alignment (rec. yes)
- U2 — sight: two sweeps, "mark three, clear.", then normal search; eyes keep the mark (rec. yes)
- U3 — after any "observ on", eyes/binoculars until gyros align, then sight (rec. yes)

## Things a resuming session would otherwise get wrong
- `POINT_READY_TIMEOUT_S` is **re-tuned** (5 → 25 s, range 5..60), not duplicated by a new constant.
- `pending_point_request` today is cleared **only** by its drain — "cancel scan" during the wait
  does not stop it (pre-existing gap, fixed by D5).
- `_advance_bounded_look` is time-based: a look started while caged burns sweeps blind (why D3/E7).
- 960 (READY) is lit *before* "observ on" is accepted; alignment is 898, 10–13 s later.
- The observ-on trigger handler runs in the poll loop before the switch is written — D2's defer
  makes the order irrelevant.
- Goal check's Q-B was withdrawn (D9: out-of-regard box ends silently, no false "clear").
