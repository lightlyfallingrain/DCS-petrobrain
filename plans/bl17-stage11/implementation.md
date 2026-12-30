# BL-17 Stage 11

Implementer · `8df125d438b63433078ca89d680c62bf25cacd01` · **READY FOR REVIEW**

- E1–E2 and Lua plan U1–U6. Migrated ten Mi-24P copilot tables to the existing Lua queue. Removed the Markdown loader, separate trigger cursors and condition columns. Verified each Lua binding against the old loader for scope, rows, readback args, speech, waits and delay. The rule guide covers porting custom tables. Registries and generated references retain their paths.
- E3–E4. The mission reset now preserves the injected trigger dispatcher, alongside the speech and radio dispatchers. The reset still drops the queued work. Poll-loop tests cover both startup cases, including the shipped cabin light rule, and readback after a switch row completes. Existing registry and polled-arg error reporting remains covered.
- E5. Host-side trigger provenance tracks the simulated reset while its firing is undelivered, while queued, during waits and through write retries. Unrelated delayed tables do not hold its gate. Tests cover a handler error, repeated firings, and a seat change during a table wait.

The roadmap gate reported a dangling link for existing IDs. Instrumentation recorded `printf=141` and `grep=0`. Prerequisite commit `d19820f5ba20862dff3cc5ae4516e5c3832aec71` uses direct input for the exact-match lookup. The standalone gate passed and a temporary fixture confirmed that a genuinely missing ID still fails.

Body-layer format, lint, source types, collection and changed-file checks passed with 3,910 tests passed and four expected failures. All 13 Lua rule files passed the complete checker using the worktree Python for its offline adapter subprocess. Generated defaults and both references are current. The command map stamp is current. Full-suite verification belongs to DoD. No live DCS check was agreed or performed.

Next, integrate the current main baseline in the feature worktree and independently verify the combined revision.
