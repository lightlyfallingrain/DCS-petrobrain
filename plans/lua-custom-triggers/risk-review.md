# Performance and security review

Performance & Security at `45166da0c3247cf2b006e0aa43a1a4e4bc091796` — **APPROVED**. No required findings.

- **Performance approved.** Custom listeners are indexed by name. One 64-unit cap covers emissions and eligible listener calls across each dispatch. Role and aircraft filtering can scan a name's full listener list. In a synthetic check with 200 eligible listeners and 50,000 Lua loop iterations per listener, dispatch invoked 63 in 25 ms on this host, reported the cap, and left the next dispatch clean.
- **Security approved.** The added Lua callbacks accept names and dispatch only declarations from successfully loaded files. Built-in names remain reserved. Dispatch inherits the caller's actor and aircraft, and its context resets on exit. Each deferred listener gets a fresh instruction hook after the emitter's hook is cleared. The sandbox and exposed action namespaces retain their existing restrictions.
- Independently ran the sandbox, engine, trigger handler, body trigger, wingman radio, and offline checker test files. All 170 tests passed. Timing covers one synthetic offline run.

Next action — independent DoD verification.
