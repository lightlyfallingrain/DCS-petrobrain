# Wingman status freshness implementation

Implementer verified code revision `5fcf1b09`. **READY FOR INDEPENDENT REVIEW**.

- The collector pairs velocity snapshots with monotonic receipt times and adds their age to the existing HTTP response. Body-layer checks that age plus local time since the request started for manual and automatic status. The mission and member gates, configured limit and legacy fallback are preserved.
- Regression coverage includes clock offsets in both directions, frozen and resumed observations, malformed ages, transport delay, delayed use, mission mismatch, manual readbacks and automatic bingo. The HTTP test exercises two valid datagrams separated by an invalid one and a collector wall-clock jump.
- Format, lint, mypy and collection passed for both subprojects. Body-layer fast checks passed 270 tests. The aircraft-layer focused run passed 11 tests. Invoking the fast-test script directly through Bash bypasses the worktree mount's executable restriction. Broader aircraft-layer runs are in progress.
- Live DCS readback timing remains unverified. Next action is independent review and full verification.
