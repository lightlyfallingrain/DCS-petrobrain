# AC-9 Mi-8 completion check

**DoD · PASSED · d677eab104f2111fbe670d53e5ee37774ef8d8ba**

- Aircraft format, lint, types and collection passed. Both accept-recovery tests passed. The full aircraft suite passed with 2,768 passes, 6 skips and 12 expected failures. The corrected test verifies ingest while connected, the accept error log, listener shutdown and cache clearing on disconnect.
- The delta since the previous DoD run contains the accept-recovery test and handoff Markdown. All production paths and other test suites retain the independently verified content. Body format, lint, types and collection passed, with 5,515 full-suite passes, 1 skip and 4 expected failures. Audio PTT and radio-channel tests passed (143), as did radio service tests (10). Lua 5.1 syntax and diff whitespace passed.
- U1 and U2 are covered by the Lua profile tests and an independent loopback with the collector, PTT capture, body hold gate, radio worker, radio service and playback API using a stub sound player. Both seats select crew and radio, flight membership works without presets, the player receives a matching reply, and disconnect revokes playback. Mi-24P legacy SPU-8 and cockpit radio checks remain covered.
- The accepted-items ledger passed. The reviewer approved the correction, and the performance and security approval applies to the identical production files. U3 is deferred and AC-9 remains open for Gazelle. BL-21 records the simulated Mi-8 radio path. Live right-seat input, pause behavior and end-to-end sound remain unverified.
- Main `0642e5c7d70ffdb19efbba6d4c192f623137bfd0` adds unrelated Git-gate changes relative to the common baseline.

Next action is integration into main.
