### DoD Check — MI-B14 (`fix/mission-start-key`)

DCS World video game add-on (Mi-24P), single-player; nothing here touches real hardware.

Performed by the main loop under `/non-agentic-workflow`. Scoped to branch tip before this commit,
`95e1e6db`, base `main` @ `402575f2`.

| Criterion | Result |
|---|---|
| Implemented as designed (`MI-B14.md`, user's design) | PASS — see `debug.md` |
| Format / lint / type (body-layer, mission-interpreter) | PASS — ruff format/check, mypy clean |
| Full suites (`fast-tests.sh --full`) | PASS — body-layer 4520 passed, 4 xfailed; mission-interpreter 608 passed, 5 skipped |
| Core logic tested, no regressions | PASS — 6 MI server tests, 2 new + 2 extended client tests |
| Reviewer required fixes | none — `review.md` APPROVED (self-review) |
| Performance / security | skipped by user direction (2026-12-17, *"skip perf and sec"*) |
| Accepted plan decisions | no `plan.md` / `U<n>`; design in the entry, all points built |
| Clean tree, all files committed | PASS |
| Roadmap entry + index | done, `#needs-flight` (desk check) |
| Next-milestone line | unchanged — transport fix, nothing downstream assumes the old flow |

### Acceptance (pending, user tests on `main`)
1. Restart MI (any mission MI has read before stays in its store).
2. Start that mission in DCS; wait for "Briefing ready."
3. Open the brief page: it shows the mission, not "no mission has started yet".
Optional: a mission MI has never read still works (the `.miz` upload path).

### Verdict
PASSED
