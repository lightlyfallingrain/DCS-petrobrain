# Definition of done

DoD independently verified `2c29ba9b24d846e0d1e16ee0e7372ed00971a8d1` against `7b4c4e1a9`. **PASSED** for integration. The review and risk approvals cover the tested code and configuration, and the radio setup findings are resolved.

- **U1–U2.** Both channel command forms reach the shipped Lua rule. It defaults Mi-24P to R-863, retains full-first and callsign-only replies, and resolves and applies a preset after each sender completes playback. Missing data elicits the agreed error on the original frequency. The runtime tests cover unsuccessful and stale completions and retain the custom channel path.
- **U3–U4.** A Mode 1 Flight call applies Lua-selected, scaled offsets to receiving wingmen. The partial reception tests verify that Three retains its assignment and Four still follows Three after subsequent polls and paired commands. The checked Python API applies goals and the DCS Lua hook executes the steering. The native formation path retains its existing behavior.
- **Independent checks.** Format, lint and types passed for body-layer, audio-adapter and radio. The full suites passed with 5,429 body-layer tests (1 skipped, 4 expected failures), 1,190 audio-adapter tests (2 skipped) and 8 radio tests. The DCS wingman hook fixture passed 74 tests. All 14 shipped Lua rule files, the command map, acceptance ledger and diff check passed.
- **Scope and limits.** RA-2, WB-B3 and WB-B11 document the delivered behavior. The setup guide names the required aircraft-layer audio target and the event relay for direct starts. Verification used simulated playback, offline fixtures and HTTP loopback. Live DCS was outside this verification.

Next action is to merge the verified feature into main.
