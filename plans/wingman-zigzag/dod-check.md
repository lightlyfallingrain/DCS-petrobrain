# Definition of Done

DoD verified `6ea36662c1715a79c7148feb80b90061c7e7ef7b` against `25223df87f1344665bdf3e1aa4a95900027de52a`. **PASSED**. Correctness review and performance and security review approved. No blockers remain.

- The shipped wingman rule ran through the Lua dispatcher and timed, actor-scoped command path. Five focused tests passed. They cover immediate detach and zig, both turn directions, three zig/zag pairs with three seconds between legs, changing lead references, the altitude floor, immediate final rejoin, and sequence recovery after brief roster loss. An expired actor produced no queued command for its replacement.
- Both aircraft expose true heading, MSL altitude, and horizontal ground speed through the scoped Lua table. An independent Lua probe confirmed both speed readings, snapshot isolation, and unavailable results for absent, lost, or excluded actors. The rules retain the existing speed goal.
- The complete Body Layer suite passed with 5,388 passing tests and four expected failures. Ruff format and lint, mypy, diff whitespace, and the 89-token command map passed. The rule checker loaded all 14 shipped Lua files. It skipped optional wording and unsampled slot dry-runs.
- WB-B6 records the callable helper and retains its open activation work. Verification used offline fixtures. No live simulator flight was agreed or run.

Next action is integration into `main` from the clean feature branch.
