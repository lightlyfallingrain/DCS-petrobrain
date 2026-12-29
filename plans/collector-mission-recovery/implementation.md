# Collector mission recovery implementation

Implementer verified code revision `89572f31`. **READY FOR REVIEW**.

- E1–E2. The collector requests missing mission state over the existing local UDP bridge. The hook replays metadata and the live survivors of its original roster on the current sequence. The collector resolves the mission file normally. Delayed or missing delivery is retried.
- E3. Replay keeps cached receipt times and file results, and ignores older or stopped mission state. The Lua recovery query preserves original slot numbers and steering state. Initial census, stop and the next mission still use the ordinary push path.
- Format, lint, mypy and aircraft-layer smoke collection passed. All 38 selected tests passed, including repeated receiver startup against the same simulated mission, duplicate handling and the Lua callback fixture. Lua 5.1 syntax and both hook syntax tests passed. The checkout is mounted noexec, so the fast-test script ran via Bash after the check wrapper's nested direct invocation was denied.
- Live DCS and paused timing remain unverified. Recovery uses the existing frame callback. The Windows collector and canonical Saved Games hook both require the update. No material design deviations.

Next action is independent implementation review.
