# Lua cockpit access and OBSERV gating

Architect · 10aeeb91bbd34d3f208922ce4c9228639329b1e6 · READY

Give Lua rules named access to the simulated cockpit using the latched aircraft's definitions and observations. OBSERV is the first consumer. The criteria are E1–E3 in [alignment.md](alignment.md).

## Design

- Keep `effector.write` and sequence rows on the existing write path. Both resolve names and named target positions against the current aircraft registry, including validation at sequence execution. Keep the existing `UNKNOWN_EFFECTOR` API refusal for invalid writes. The poll engine must skip unresolved names or values if a queued request ever reaches a different registry. Preserve readback, retries and the existing queue boundary.
- Add `effector.read(name)` for the observed named position. Use the current registry and the same value matching as the effector engine. Return `nil` for a known switch without a matching observation, including readback that has yet to be configured in `polled.toml`. A queued or assumed write does not affect this result. If equivalent value names exist, the first declared name wins.
- Add `indicator.read(name)` for the current aircraft's declared indicator. Keep a named indicator map in the resolved `PolledSet`, separate from its diagnostic labels, and include only definitions surviving validation and the watch cap. Use optional `kind = "lamp"` to return a boolean with the existing lamp interpretation. Default to an unmodified finite numeric sample for a gauge. Absent samples return `nil` for both. Unsupported names and bad Lua arguments to either reader raise rule runtime errors.
- Resolve reads through callbacks in the live rule context, using the existing continuously watched feed. The poll thread publishes an aircraft-tagged snapshot of last valid watched samples by wholesale replacement. Merge only values from confirmed watch sets and allowed args. Keep the last reading across missed polls in that mission and clear the snapshot on reset. Use the existing collector export-session cache invalidation and body aircraft latch. No extra reads or telemetry subscriptions per rule invocation.
- Remove the bespoke `param.guidance_ready()`. Both speech rules retain their Mi-24P filter and Lua seat check. OBSERV on checks `indicator.read("ready_lamp") == true` so unknown and unlit both receive the existing refusal. OBSERV off works during power-up. Keep their asynchronous transition actions, pending look lifecycle and the existing trigger sequences. Independently guard the direct OBSERV actions and the legacy derived `param.observ()` at the API boundary, requiring a latched Mi-24P with the 9K113. Expose `param.aircraft()` as the latched type or `nil`; the shared scan-mark rule checks for Mi-24P before asking for OBSERV status. Other aircraft can still scan marks.
- Keep simulator mappings, automatic sight transitions, other system operations and transport unchanged. No arbitrary cockpit addresses are exposed to Lua.

## Verification

Run the shipped commands and unfiltered probe rules against Mi-24P, a different aircraft and no latch. Cover switch known/unknown state and queued writes, lamp true/false/unknown, finite numeric gauge readings, unknown reads and write refusals, sequences, reset and readback continuity. Exercise deferred-look confirmation and cancellation, existing switch speech, and non-Mi-24P mark scans. Update the rule checker to resolve names against the same aircraft configuration so shipped rules dry-run with the APIs. Check body-layer format, lint, types and targeted tests, rule compilation and the command map. DoD runs the full body-layer suite. No live simulator check was agreed.

## Decisions Requiring User Input

- U1 **Answered.** Gate the full OBSERV-on and OBSERV-off commands to the Mi-24P, with seat and readiness policy in Lua.
- U2 **Answered.** Provide named switch read/write and indicator read access for Lua, with errors for unsupported aircraft systems enforced at the API boundary.

Next action is implementation against E1–E3 after the plan alignment check.
