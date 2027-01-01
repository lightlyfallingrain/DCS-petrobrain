# Cockpit API review

Reviewer · 7a36267ccde251f07cc720d9689b639966ca86f0 · APPROVED

- E1 / U1. Both shipped commands filter to the Mi-24P and check the seat in Lua. OBSERV on requires a lit READY indicator. OBSERV off keeps deferred-look cancellation and requires no READY reading. The existing transition drain and switch sequences handle the effects and readback.
- E2 / U2. Production reads resolve through the latched aircraft's definitions and confirmed watched feed. The switch reader uses the engine's position matching. Lua distinguishes an unlit lamp, a numeric gauge reading and an unavailable sample. The snapshot retains valid readings across missed polls and resets with the crew console.
- E3. Unfiltered calls to unavailable cockpit definitions and to direct OBSERV state and action APIs fail before setting a transition. The existing write and table bindings validate the live registry, and queued rows and individual writes also validate their value before executing. The shared mark rule can still scan without the 9K113, including on an incomplete Mi-24P profile. The capability probe implements the plan's fallback without a type-only test in Lua.

Independently ran 127 focused tests covering Lua, effectors, aircraft configuration, the telemetry poll path, OBSERV, deferred looks and mark scans. The 14-file rule check, 89-token command map and diff whitespace check passed. Verification used simulated telemetry.

Next action is performance and security review.
