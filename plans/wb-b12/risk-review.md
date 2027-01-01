# WB-B12 performance and security review

Performance & Security · `b5dab44457bc3144607083b6419e878f56605051` · **APPROVED**

- **Performance approved.** The crew poll admits presentation to one independent worker with four pending slots. The worker releases the queue lock before using a separate client with a 250 ms transport timeout. Entries expire after 500 ms of wall time or expiry of the simulated cue. Mission changes and shutdown clear pending work without joining the worker. An already dispatched attempt can finish. Blocked-transport fixtures verify that accepted flare cues and radio replies continue, duplicate requests consume a single release, and old queued work is cleared even on a mission restart with the same sequence.
- **Bounded observation cost.** Detection reuses the scan cadence and one rotating budget of 12 observer rays per batch. Fog rides the existing batch. Tracks and cues age out, and stock and accepted releases are mission-scoped. The DCS command hook drains at most 20 datagrams per frame and caps accepted flare attempts per slot at eight.
- **Security approved.** Recovery uses a closed wire schema and consumes its exact local submission receipt bound to mission, radio epoch, sender, frequency and payload. The worker rechecks recipients and tuning. Cockpit hear metadata remains private to the origin host. Callsign authority and episode checks precede actions. Presentation uses the same validated aircraft command and loopback Lua hook with its sequence and release ID checks. The worker does not retry and introduces no new listener or authority.

Focused verification passed 62 body tests on the final repair. Prior focused radio, aircraft and Lua syntax checks remain applicable because those paths are unchanged. Simulator presentation and live timing were unavailable.

Next action is independent completion verification.
