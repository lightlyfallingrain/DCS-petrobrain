# Collector mission recovery implementation

Implementer verified code revision `095f6945`. **READY FOR REVIEW**.

- E1–E2. The collector requests missing mission state over the existing local UDP bridge. The hook replays metadata and the live survivors of its original roster on the current sequence. The collector resolves the mission file normally. Delayed or missing delivery is retried.
- E3. Replay preserves receipt times, file results, original slots and steering state. A cold body-layer adopts recovered metadata after empty polls, including the briefing route, without running mission-start actions. The API adds `recovered=true` only for replay. Known-sequence handling and ordinary mission pushes retain their existing behavior.
- Format, lint, mypy and aircraft-layer smoke collection passed. All 38 selected tests passed, including repeated receiver startup against the same simulated mission, duplicate handling and the Lua callback fixture. Lua 5.1 syntax and both hook syntax tests passed. The checkout is mounted noexec, so the fast-test script ran via Bash after the check wrapper's nested direct invocation was denied.
- For the provenance amendment, focused Ruff and both subprojects’ mypy passed. Body-layer mission-reset tests passed (44). Aircraft-layer receiver and API tests passed (21 across two runs, with four fixture-setup errors from the full temporary filesystem rerun successfully on tmpfs).
- Live DCS and paused timing remain unverified. Recovery uses the existing frame callback. The Windows collector, canonical Saved Games hook and body-layer require the update. No material design deviations.

Next action is independent implementation review.
