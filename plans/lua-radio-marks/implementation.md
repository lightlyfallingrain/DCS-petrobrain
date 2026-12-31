# Implementation

Implementer verified revision `876cddccc53e5c0cd4136398c49d58ff7d78c1e0`. **READY FOR REVIEW.**

- U1 / E1–E4. The shipped Lua command composes the spoken mark and grid from the exact stored coordinate. An intercom acknowledgment commits the send, and radio reception lets wingmen store the communicated grid independently of cockpit playback. Radio accepts the leased startup preset only for a positively identified Mi-24 profile and the matching mission sequence and collector receipt. Multi-frequency subscriptions retain singleton compatibility.
- U2 / E3–E4. Effective cockpit radio selection and power determine transmission. Seat-local ICS switches clear the path, and receive gain determines local audio eligibility. Aircraft-layer rechecks frequency and gain at playback.
- U3 / E5–E7. Speech, explicit Lua commands, and debug orders cross the radio boundary before reaching a wingman. Received peer commands are scoped by the sender's live registration, owning host and the intended recipients that actually heard the call. Lua retains formation queries in their original scopes, permits direct self-assignment for autonomous actors, and isolates dispatch authority across threads. Peer sends require confirmed roster synchronization and the service checks their expected source frequency. Cover Me requires the whole addressed flight, and one member's order replacement preserves its partner's still-current lease.
- U3 / E5–E7. Accepted readbacks and contact reports continue when local playback is silent, interrupted or unavailable. Failed radio submissions do not continue. Mission and member replacement discard stale scoped actions. Player speech remains input only.

Body-layer verify passed with 4,032 changed-file tests, one skip and four expected failures. Regressions exercise formation reads and self-assignment, and a loopback peer retune where membership updates fail before recovery. Aircraft-layer and radio were unchanged by the repair and previously passed with 1,412 and nine tests. Shipped Lua wording and the command map passed. Cockpit switch behavior has no live DCS verification.

Next action is independent review and full-suite verification.
