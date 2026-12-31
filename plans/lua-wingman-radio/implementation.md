# Lua wingman radio commands

Implementer verified `1031ccbc12eca3ab2837a17b2fa0427170b55c9f`. **READY FOR REVIEW**.

- E1 and U1. The stock channel and formation calls run their Lua handlers. Rules choose whether to request an action and what to say. The radio exchange handles delivery. Both actions are documented for custom rules.
- E2. The retune is staged during a live reception and attached to its reply exchange. The existing sender, frequency and transmission checks gate each retune. A failed handler or immediate custom trigger discards the staged retune. Delayed handlers have no retune authority.
- E3 and E4. The Lua radio formation action requires whole-flight reception, allows one attempt per exchange and reports native failure. The queued Lua formation setter remains available. Both use the shared manager preset.

Body-layer changed-file checks passed, including format, lint, types, test collection and 1,822 tests. The focused set passed 180 tests. It exercises edited stock handlers, differently named custom handlers, a single send attempt, failed channel sends, delayed and failing custom triggers, and acknowledgement before retune through the real loopback radio service. The 14-file Lua rule checker, Lua syntax, generated defaults, command map and diff whitespace passed. The vocabulary and patterns did not change. Verification was offline.

Next action is independent review and full-suite verification.
