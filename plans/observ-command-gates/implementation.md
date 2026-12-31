# Cockpit API implementation

Implementer · b23ab829a2ea47c72b13a21ab8a3a78ecfe84386 · PASSED

- U1 / E1. The Mi-24P speech rules check the operator seat and use the named READY lamp for OBSERV on. OBSERV off works during power-up. Both use the existing asynchronous sequences, switch readback and deferred-look lifecycle.
- U2 / E2–E3. Lua reads observed named positions with `effector.read`, and boolean lamps or numeric gauges with `indicator.read`. A supported item without a known reading returns `nil`. Readings come from the confirmed watched set and are reset each mission. Unsupported reads raise a rule error, invalid writes are refused by the aircraft registry, and queued invalid values cannot execute.
- A shared `param.observ_available()` probe uses the same capability test as the strict OBSERV APIs. This covers an incomplete Mi-24P profile as well as other aircraft. The ordinary scan-mark action remains available.

The checked tip incorporates main at `a72bc4a06`; its only additions to the implementation commit are upstream wingman documentation and its verdict. Body-layer format, lint, types and targeted suite passed with 4,028 tests passing, one skipped and four expected failures. The 60 focused cockpit and scan tests passed. The rule checker validated 14 files, and the command map is current for 89 tokens. Checks used simulated cockpit telemetry. No live simulator check was performed.

Next action is independent review at the checked source and configuration revision.
