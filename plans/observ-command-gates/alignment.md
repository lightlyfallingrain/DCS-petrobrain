# Goal alignment

## Goal check

Goal Aligner · bf59fbeb3ddefa54b91d37f6e76d3a4eeae78aa4 · ALIGNED on intent

Let Lua authors operate simulated aircraft systems using what Petrovich can observe and control in the current cockpit.

### Accepted expectations

- E1. Restrict both OBSERV commands to the Mi-24P. Lua checks Petrovich's operator seat for both and guidance readiness for on. Off must work during power-up.
- E2. Lua can read named switch positions, write switches through the existing effector API and read named lamps and gauges. Preserve numeric gauge readings. OBSERV is the first use of this capability.
- E3. The API itself rejects unsupported system access as an error, even from a rule missing an aircraft filter. No fabricated reading, switch action or pending transition may result. This includes direct OBSERV calls and queued switch operations.

### Inferred continuity and evidence

- E1/E3. BL-18 specifies a bare “Unable.” for ordinary commands lacking equipment. An invalid rule accessing another cockpit's system is a separate API error. Shared commands still work. In particular, `marks.lua` currently checks `param.observ()` unconditionally. Other aircraft must retain ordinary mark scans without recommending OBSERV.
- E2. A supported instrument awaiting a sample has unknown state, distinct from zero, off and an unsupported name. Use observed positions even after a pending write. Preserve the guidance lamp interpretation and last valid same-mission reading across missed polls (`sight_effector.refresh_readback`). Never borrow readings from another aircraft or mission.
- E1/E2. Preserve early refusal, the deferred look confirmation, off cancellation, hands-busy timing and switch-row readback. The guidance READY lamp and later gyro alignment have separate roles. Existing engagement and automatic OBSERV-off paths continue to work.

### Decision and next action

The current speech filters address E1. The bespoke readiness reader and unguarded OBSERV actions leave E2/E3 open. Proceed to architecture using aircraft-specific mappings and keep unrelated system migrations outside this change. No outstanding user decision.
