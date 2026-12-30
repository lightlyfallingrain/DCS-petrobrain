# Definition of done

DoD at `05568890b8fa68e77d734ba12530d9a89ac8a4bb` against `main` at `77d2a93c6` — **PASSED**.

- E1, E2 and U1. Verified one load-time declaration can serve listeners in any file and in either declaration order. The loader discards registrations from failed files, diagnoses undeclared names and top-level fires, and keeps built-in names reserved. The U1 decision was checked directly against the implementation, tests and docs because the ledger script expects a standalone Answered marker.
- E3 and E4. Verified crew, built-in trigger and wingman radio dispatch carry the originating actor and aircraft into the event queue. Coverage includes FIFO ordering, listener and emitter errors, the shared work limit, and a fresh registry on reload. Offline checking validates emissions and exercises listeners independently.
- Independent body-layer verification passed formatting, lint, types and the full suite with 5,303 passed and four expected failures. The offline checker passed all 13 shipped Lua files with wording and slot samples. The command map is current and the diff has no whitespace errors.
- Correctness and performance/security reviews have no outstanding findings at this code revision. BL-B95 records the completed custom-trigger scope. Verification used offline tests and simulated poll and radio dispatch. No live flight check is required.

Next action — integrate the tested feature into clean `main`.
