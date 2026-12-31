# Cockpit API risk review

Performance & Security · e0bedd4f0aa84fe381c180857efc0b41dccb24fb · APPROVED

- **Performance approved.** The poll loop reuses its confirmed watched-argument response and replaces one bounded snapshot. Lua reads perform local lookups with no transport calls. The existing watch cap is 64 arguments. A synthetic full-cap refresh took 13.6 µs per update on this host (best of three runs of 30,000 updates).
- **Security approved.** Readers resolve configured names against the latched aircraft, return only scalar observations, and use per-file Lua tables. The snapshot rejects invalid and nonfinite numbers and clears on mission reset. Unsupported names and direct OBSERV calls fail at the API boundary. Writes and queued targets remain subject to the live effector registry. The diff adds no transport endpoints or dependencies.

76 focused tests passed for Lua cockpit reads, effectors, registry validation and sight readback. Verification used simulated telemetry and a local microbenchmark.

Next action is independent DoD verification.
