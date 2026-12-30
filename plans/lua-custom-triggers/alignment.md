## Goal check

Goal Aligner at `77d2a93c61731d9f65955e8de843166428605800` — **ALIGNED** on named events. Startup timing awaits the user's answer.

Petrobrain is a single-player DCS World flight-simulation video game add-on with no real hardware. A rule author can signal a crew event once and let several files contribute the appropriate simulated response without repeating the originating condition.

- **E1 (requested)** A Lua rule can declare and fire `foo-bar`. Existing `when.trigger` handlers in the same or another file respond. BL-B95 and the user's sketch establish this goal. The prior trigger explore, answers 3–5, supports name-only events with role filtering.
- **E2 (recommended)** Declare once anywhere in the loaded set. A listener needs only its binding, even if its file loads first. Preserve diagnostics for undeclared names and reserve code events against imitation. The prior trigger alignment anticipates forward references. Accepting any spelling silently would hide a missing crew response. A discarded file or previous mission must leave no declarations behind.
- **E3 (inferred from existing behaviour)** Each eligible listener runs in established order with the current role and aircraft. Speech and trigger sources both matter. Keep wingman responses with their originating actor. In body.py the speech entry provides aircraft while the trigger entry also provides role. Verify both with role-specific listeners. Preserve the caller's speech, isolate failed listeners and bound cycles so a script cannot stall the crew.
- **E4 (open)** The sketch places fire at top level. Handler-only firing gives the event a current actor and makes accidental top-level calls diagnosable. If startup firing is desired, later files must hear it once the mission has a valid crew context. README.md documents mission reloads and tools/check_rules.py loads rules repeatedly for validation. A file load alone is ambiguous as a startup signal.

Next action — architect the common behaviour and settle E4 with the pending user response before choosing startup semantics.
