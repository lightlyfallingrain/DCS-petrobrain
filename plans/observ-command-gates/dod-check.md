# Cockpit API Definition of Done

DoD · 6d1a29390edeb32be254978af5ca92e3611e90b7 · PASSED

- U1 / E1. Both speech rules select the Mi-24P and check Petrovich's operator seat. OBSERV on checks the named READY lamp. OBSERV off works during power-up and cancels the deferred look. The poll loop still handles both switch sequences, hands-busy timing and readback.
- U2 / E2–E3. The live Lua bindings use the latched aircraft's definitions and confirmed cockpit observations. Tests cover named positions, typed lamps and gauges, unknown readings, mission reset, unsupported access from unfiltered rules and queued values absent from the active registry. The shared mark scan still works without OBSERV.
- Independently passed body-layer format, lint and type checks, the 14-file rule check, the 89-token command map, diff whitespace and the full body-layer suite with 5,455 passed, one skipped and four expected failures. Reviewed both approval records and verified the committed revision includes integration baseline `a72bc4a06`.

Verification used simulated telemetry. No live simulator check was agreed or performed. This follows the completed work in BL-18 and BL-B161 and adds no roadmap milestone.

Next action is orchestration of the merge.
