# Lua wingman radio commands

Implementer verified `9d21945eef2a96d7a1a6ed34270a42e742e5f625`. **READY FOR RE-REVIEW**.

- E1 and U1. The stock channel and formation calls run their Lua handlers. Rules choose whether to request an action and what to say. The radio exchange handles delivery. Both actions are documented for custom rules.
- E2. The retune is staged during a live reception and attached to its reply exchange. The existing sender, frequency and transmission checks gate each retune. A failed handler or immediate custom trigger discards the staged retune. Both radio actions are bound per handler to the current dispatch, including immediate listeners. Concurrent crew rules, nested ordinary dispatches and delayed handlers have no live radio authority. Radio slot integers outside Lua's signed 64-bit range are declined before table conversion.
- E3 and E4. The Lua radio formation action requires whole-flight reception, allows one attempt per exchange and reports native failure. The queued Lua formation setter remains available. Both use the shared manager preset.

Body-layer changed-file checks passed, including format, lint, types, test collection and 1,825 tests. The focused set passed 228 tests, including the concurrent crew-rule interleaving and oversized channel slots of both signs. It exercises edited stock handlers, differently named custom handlers, a single send attempt, failed channel sends, delayed and failing custom triggers, and acknowledgement before retune through the real loopback radio service. The 14-file Lua rule checker, Lua syntax, generated defaults, command map and diff whitespace passed. The vocabulary and patterns did not change. Verification was offline.

Next action is independent re-review and full-suite verification.
