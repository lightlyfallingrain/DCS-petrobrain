# BL-17 Stage 11 definition of done

DoD · `3ea65586158ef6fef841c89d95bf70c1da47e393` · **PASSED**

- E1–E2 and Lua plan U1–U6. Independently loaded the ten original procedures from baseline `961304be` and compared actual Lua dispatch payloads. Scope, ordered rows, values, waits, speech, delay and readback arguments matched. Pilot-role and other or unknown aircraft dispatches skipped all ten. The Markdown loader is retired and the rule guide covers custom procedures.
- E3–E5. The poll loop dispatches Lua before advancing the FIFO and checks the reset gate afterward. Mission rollover keeps the rule dispatcher and clears old work. The suite exercised ground and airborne setup with cabin lighting, switch confirmation after completion, repeated firing, role changes during a wait, and origin tracking through handler failures, queued waits and retries. The reviewed serial ordering and dispatch-time role apply.
- The full body-layer suite, including slow scenarios, passed with 5,300 passed and four expected failures. Format, lint, source types, all 13 rule files, generated defaults and both references, command map, Bash syntax, roadmap consistency and diff checks passed. The roadmap checker independently accepted a known ID and rejected a missing ID. The accepted-items ledger has no numbered decisions in this plan, so its referenced decisions were checked manually.

Correctness and risk reviews are approved with no outstanding findings. BL-17 records Stage 11 complete and links the migration guide. No live DCS check was agreed or performed. Next, merge after confirming the tested code and configuration match the integration tree.
