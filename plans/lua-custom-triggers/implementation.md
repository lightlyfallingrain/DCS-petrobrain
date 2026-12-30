# Implementation

Implementer at `a276c02c4b52e00dc22f6f40ded308c9e40dd898` — **READY FOR REVIEW**.

- E1–E2. The loader collects declarations transactionally per file and resolves listeners after load. Custom names are shared within the current rule set. Duplicate declarations are harmless and built-in names are reserved.
- E3. Speech and trigger dispatch preserve the originating actor, aircraft and radio scope. Custom events drain in FIFO order after the emitting handler exits its Lua budget context. The 64-unit dispatch limit counts emissions and custom listener invocations. Failed handlers discard their own emissions. A speech origin keeps its readback and adds an action-file error if a custom listener fails.
- E4 / U1 delivered. Registration is a load-time API. Firing is a handler API. Top-level fire is diagnosed, and a reload resolves a fresh registry.
- Lua API and authoring guide describe the contract. BL-B95 records the custom-trigger slice while retaining the wider deferred scope.

Verification: body-layer format, lint, types, test collection and fast suite passed (3969 passed, 6 deselected, 4 expected failures). The final focused run covered 141 tests, including reload, forward references, diagnostics, FIFO, cycle limits, body poll delivery, radio recipient scope, and the offline checker. The checker exercises listeners individually across its synthetic scenarios and validates emissions in each handler. No live flight check is in scope.

Next action — independent implementation review.
