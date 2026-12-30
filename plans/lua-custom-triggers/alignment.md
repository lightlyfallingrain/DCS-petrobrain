## Goal check

Goal Aligner at `77d2a93c61731d9f65955e8de843166428605800` — **ALIGNED** on named events fired inside handlers.

Petrobrain is a single-player DCS World flight-simulation video game add-on with no real hardware. A rule author can signal a crew event once and let several files contribute the appropriate simulated response without repeating the originating condition.

- **E1 (requested)** A Lua rule can declare and fire `foo-bar`. Existing `when.trigger` handlers in the same or another file respond. BL-B95 and the user's sketch establish this goal. The prior trigger explore, answers 3–5, supports name-only events with role filtering.
- **E2 (recommended)** Declare once anywhere in the loaded set. A listener needs only its binding, even if its file loads first. Preserve diagnostics for undeclared names and reserve code events against imitation. The prior trigger alignment anticipates forward references. Accepting any spelling silently would hide a missing crew response. A discarded file or previous mission must leave no declarations behind.
- **E3 (inferred from existing behaviour)** Each eligible listener runs in established order with the current role and aircraft. Speech and trigger sources both matter. Keep wingman responses with their originating actor. In body.py the speech entry provides aircraft while the trigger entry also provides role. Verify both with role-specific listeners. Preserve the caller's speech, isolate failed listeners and bound cycles so a script cannot stall the crew.
- **E4 (confirmed by user)** Only handlers may fire events. Diagnose a top-level fire at load time. Loading or reloading a rule file must never trigger this crew response.

Next action — architect handler-only firing and verify E1–E4 through the rule loader and dispatch entry points.
