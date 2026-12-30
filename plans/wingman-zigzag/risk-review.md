# Performance and security verdict

Performance & Security assessed `48d959d65ea41b2cc755850f70f575bb99d7922c`. **APPROVED** for performance and computer security.

- Performance. Telemetry reads only existing poll snapshots. Roster lookup is bounded by the flight and projection uses the existing per-theatre transformer cache. In the native player-lead test fixture, five batches of 5,000 warm reads measured a median of 5.2 µs per read. The rule retains one pending leg per actor with six flight goals on the successful path. Reconnect retries preserve that leg and stop at actor expiry. Existing custom trigger queue and per-poll work caps apply.
- Security. The Lua API takes no actor input, checks the active scope and returns a fresh table of scalar fields from current own-flight samples. It uses existing actuator validation and queues. A replaced actor fails the generation check. No network entry point, dependency, persistent data or expanded sandbox capability was introduced.

All 165 focused sandbox, radio, formation and zigzag tests passed, including reconnect and actor replacement. A separate scope check verified inactive, lost, excluded and included recipients. `git diff --check` passed. Timing used an offline fixture and covers warm telemetry reads; no live simulator profile was taken.

Next action is independent DoD verification.
