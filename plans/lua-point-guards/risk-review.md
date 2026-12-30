# Performance and security review

Performance & Security · APPROVED · `8439dd346eea67de92bb90cb77d26c96f48d88a0` at `8ad5e88fc095e3ca5278d4872b0784e05c230d1b`

- **Performance approved.** The loader reads one fixed file per rule-set load and evaluates it once for each of the two shipped importers. Dispatch calls a local Lua function with the existing lookup and no file read. In an offline benchmark of all 103 shipped rules, baseline and feature load medians were 2.12–2.18 ms and 2.30–2.51 ms. The out-of-range mark refusal took 8.02–8.11 µs and 8.06–8.49 µs respectively. Medians were taken across five batches per process with two processes per revision and warmed files from identical temporary storage.
- **Security approved.** The only import name is `tools`, resolved to a fixed sibling of the configured rules. The same text-only compiler, action wrappers and instruction hook apply. The private module environment omits registration and loading interfaces, and the per-file export cache isolates helper state. Existing action namespace tables retain their existing sharing. The focused run passed 91 sandbox, loader, engine and point tests, including wrong names, unavailable APIs, malformed and refused initialization, and load budget exhaustion. A separate bounded-work probe confirmed that the dispatch budget stops an over-budget helper and the next unrelated rule still dispatches.

No new dependencies or required fixes. Verification was offline. Next action is independent DoD.
