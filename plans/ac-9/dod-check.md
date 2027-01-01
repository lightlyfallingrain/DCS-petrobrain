# AC-9 Mi-8 completion check

**DoD · FAILED · 9d62f53f94a863375abab8f81d2fbb910748cffa**

- Aircraft format, lint, types and collection passed. The targeted suite had 1 failure and 1,469 passes. The full suite had the same failure, with 2,767 passes, 6 skips and 12 expected failures.
- `test_collector_server_accept_errors.py::test_unexpected_accept_error_is_logged_loudly_and_the_loop_recovers` passes on main and fails here. It asserts the ingested trigger is still cached after closing the client and joining the collector. The required disconnect reset has already cleared it. Verify ingest before closing, retain the accept-error and shutdown assertions, and verify the cache is empty afterward.
- Body format, lint, types and collection passed. Body targeted tests had 3,939 passes, 1 skip and 4 expected failures. Body full tests had 5,515 passes, 1 skip and 4 expected failures. Audio PTT and radio-channel tests passed (143), as did radio service tests (10), Lua 5.1 syntax and diff whitespace.
- U1 and U2 are covered by the Lua profile tests and an independent loopback with the real collector, PTT capture, body hold gate, radio worker, radio service and playback API using a stub sound player. Both seats select crew and radio, flight membership works without presets, the player receives a matching reply, and disconnect revokes playback. Mi-24P legacy SPU-8 and cockpit radio checks remain covered.
- The accepted-items ledger passed and both reviews were approved. U3 is deferred and AC-9 remains open for Gazelle. BL-21 records the simulated Mi-8 radio path. Live right-seat input, pause behavior and end-to-end sound remain unverified. Main `0642e5c7d70ffdb19efbba6d4c192f623137bfd0` only adds unrelated Git-gate changes relative to the common baseline.

Next action is to update the accept-recovery test and reverify before integration.
