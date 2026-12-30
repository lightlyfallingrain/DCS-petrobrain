# Firing events trigger

DoD · 32657eb93144647b271b70aa83c2c0e1dc4c4b5d · **PASSED**

- The normal body-layer poll flattens each non-empty firing record page and invokes the registered Lua trigger once. An independent exercise of the committed poll branch verified multiple initiators and skipped empty, unavailable and failed reads.
- Each matching handler receives its own Lua array, with copied position tables and both endpoint classes. Collector acknowledgements stay in the transport. The loopback timeout test confirms a received page remains available to the poll if its acknowledgement times out.
- The collector's 128-record page bounds conversion per handler. The existing Lua dispatch budget still applies. Existing triggers retain their argument behavior. Raw records go to explicitly bound Lua rules.

Body-layer changed-file verification passed format, lint, strict types, collection and targeted tests. An independent focused run passed 124 tests. The rule checker accepted a synthetic handler that accessed the firing payload. The integration diff passed whitespace checks.

This is a body-layer follow-up to AC-B25. No live DCS check was agreed. Next action is integration into main.
