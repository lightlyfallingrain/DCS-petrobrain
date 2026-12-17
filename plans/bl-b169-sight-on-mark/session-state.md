# BL-B169 sight on mark — session state / resume point

**Transient working file. Deleted at DoD.** Mode: non-agentic (`/non-agentic-workflow resume bl-b169-sight-on-mark`)

Video game add-on context: Petrobrain is a hobby add-on for the DCS World flight-simulation video
game; nothing here touches real hardware.

Branch: `feature/bl-b169-sight-on-mark` · worktree `/Users/sg/Code/DCS-petrobrain-bl-b169` · tip: see
`git log -1` (the segment-1 commit) · base `main` at `aa1b3da6`

| Segment | State | Outputs |
|---|---|---|
| 1 Goal/Arch/Plan align | done — U1–U3 answered | alignment.md (goal check; plan checks, latest ALIGNED after Amendment 2), plan.md (D1–D12, Amendments 1–3) |
| 2 Implement/Debug + review | done — review APPROVED (pass 2, self-review) | implementation.md, review.md |
| 3 Perf + security | done — both APPROVED (self-review) | performance.md, security-review.md |
| 4 DoD + merge | not started | dod-check.md |

## Next action
Segment 4: DoD role (`.claude/agents/dod.md`) -> `dod-check.md`, full suite, roadmap entry, test
card naming `main`; delete this file in the DoD commit; `/merge` on PASSED.

## User decisions this session
- U1 — yes (2026-12-17). U3 — yes (2026-12-17).
- U2 — user asked *"why is 9K113 and eyes behaviour different?"* Answer given: no design reason —
  eyes use `point.scan` (standing, user 2026-12-13), sight reuses `look`'s bounded look. Offered:
  sight also stays on the mark while the scan stands, "mark N, clear." once after the first full
  pass, "cancel scan" ends both. User (2026-12-17): *"sight like eyes, wherever commanded (within gimbal limits of course)"* -> plan Amendment 2 (D11, standing, no "clear"). Then on the gimbal fallback, user: *"Any scan command applies to all optics ... If one or more is not available (off or out of limits) simply do not use it. There must not be a separate scan where 9K113 looks somewhere completely different."* -> Amendment 3 (D12). Clarified: "look" unchanged; default = full scan, the sight covers its reachable part when OBSERV on.

## Open questions for the user
- (none)

## Things a resuming session would otherwise get wrong
- `POINT_READY_TIMEOUT_S` is **re-tuned** (5 → 25 s, range 5..60), not duplicated by a new constant.
- `pending_point_request` today is cleared **only** by its drain — "cancel scan" during the wait
  does not stop it (pre-existing gap, fixed by D5).
- `_advance_bounded_look` is time-based: a look started while caged burns sweeps blind (why D3/E7).
- 960 (READY) is lit *before* "observ on" is accepted; alignment is 898, 10–13 s later.
- The observ-on trigger handler runs in the poll loop before the switch is written — D2's defer
  makes the order irrelevant.
- Superseded D1/D2/D7/D8-trigger/D9 were **not** built (Amendment 2); the 4 runner spy tests in
  `test_sight_serves_the_scan.py` are what pins U3/D12 wiring.
- `test_body.py::test_crew_text_poll_loop_survives_a_raising_poll_and_keeps_going` is a timing flake
  under `fast-tests.sh` (BL-B170), not caused by this branch.
- Goal check's Q-B was withdrawn (D9: out-of-regard box ends silently, no false "clear").
