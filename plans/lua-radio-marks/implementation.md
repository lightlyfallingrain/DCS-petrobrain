# Implementation

Implementer verified revision `e697791320ecf81ecf846685cfcbe5ac9ca37332`. **READY FOR REVIEW.**

- U1 / E1–E4. The shipped Lua command composes the spoken mark and grid from the exact stored coordinate. An intercom acknowledgment commits the send, and radio reception lets wingmen store the communicated grid independently of cockpit playback. Radio accepts the leased startup preset only for a positively identified Mi-24 profile and the matching mission sequence and collector receipt. Multi-frequency subscriptions retain singleton compatibility.
- U2 / E3–E4. Effective cockpit radio selection and power determine transmission. Seat-local ICS switches clear the path, and receive gain determines local audio eligibility. Aircraft-layer rechecks frequency and gain at playback.
- U3 / E5–E7. Speech, explicit Lua commands, and debug orders cross the radio boundary before reaching a wingman. Received peer commands are scoped by the sender's live registration, owning host and the intended recipients that actually heard the call. Lua keeps direct authority for same-actor autonomous behavior and isolates dispatch authority across threads. Cover Me requires the whole addressed flight, and one member's order replacement preserves its partner's still-current lease.
- U3 / E5–E7. Accepted readbacks and contact reports continue when local playback is silent, interrupted or unavailable. Failed radio submissions do not continue. Mission and member replacement discard stale scoped actions. Player speech remains input only.

Aircraft-layer and radio verify passed with 1,412 and nine tests. Body-layer format, lint, types and collection passed. Its changed-file test run had 4,031 passes, one skip and four expected failures. The follow-up commit only formatted the mission lifecycle regression, and its 19-test file passed again. Loopback and rule tests cover peer and debug routing, muted reception, exact grid edge conversion, startup lease identity, scoped Lua authority and split element orders. Shipped Lua wording and the command map passed. Cockpit switch behavior has no live DCS verification.

Next action is independent review and full-suite verification.
