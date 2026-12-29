# WB-B9 · Performance and security

Performance & Security · a31cc3a55c87fddb1f8f0f4d72256329f4423a0f · **APPROVED**

- **Performance approved.** Four-ship recognition scans a three-entry roster and tracks one two-member element. Each paired order resolves one goal and makes at most two sends through the existing timeout-bounded client. Flight-wide batching preserves the existing per-recipient sends. Pair retirement replaces old goals before the next retry. A call to Three can take one additional request. No live timing was measured.
- **Security approved.** The worker retains Four’s eligibility through mission epoch, receiver identity and frequency checks. The manager rechecks current roster identity, valid life and telemetry age before applying the goal. Speech values pass through existing strict numeric bounds and the resolution path, with no additional listener or executable payload. Lexicon generation adds one pronunciation and no runtime dependency.
- The independent radio and worker suites passed 78 tests, including Four’s lost eligibility, stale mission and roster cases, and supersession. The actual simulated trajectory remains unverified.

Next action is Definition of Done verification.
