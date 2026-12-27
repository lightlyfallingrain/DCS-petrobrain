# WB-8 implementation

Role: Implementer
Assessed input revision: `0ab6b0681e6432efc3552aa1fed236ad3d5fda9b`
Verdict: **Implemented. Ready for review with baseline check failures.**

- **U1, U8, U9:** Standalone stdlib radio service, launcher entry, and RA-1 roadmap migration.
- **U2, U5:** Mi-24 seats use their own SPU-8 selector and share live tuning from devices 49 and 51.
  Preset tuning resolves to Hz via the device's effective frequency. Missing reads close the path.
  The HTTP contract exposes separate effective transmit and receive paths. Other aircraft remain
  deferred. Arg 660 does not gate routing because native behavior remains unverified.
- **U3, U6:** Wingman audio carries frequency through the audio adapter. The collector applies
  frequency and gain at playback. Petrovich's wingman-lost lines use intercom.
- **U4, U7:** Body-layer registers a configured fixed frequency, sends matched command data, and
  runs rules only for recipients. Wingman readbacks and triggers transmit on their registered net.
  Membership refreshes every five seconds and expires after fifteen seconds without renewal.
  The service returns a session identifier with its receive cursor so the body can recover on restart.

## Verification

- Addressed the review's deployment finding. Export and collector now agree on `2026-12-27`.
  The radio setup documents the complete Lua bundle and launcher options. Export stamp parity,
  Lua telemetry, radio state and playback tests passed (74). Lua 5.1 syntax and the diff check passed.
- Format, lint, types and targeted tests passed for radio (4), body-layer (3,623 passed, 6 deselected,
  4 xfailed), audio-adapter (488 passed, 1 skipped) and launcher (5). Body-layer mypy and 40
  wingman-radio tests passed again after final client exception handling.
- Aircraft-layer format, lint and types passed. Focused Lua, radio state and playback tests passed
  (60). Broad aircraft tests passed 1,162 and failed 3. All 3 failed on the untouched baseline
  with the same environment: collector blocked-accept shutdown and two flight-law digest tests.
- Loopback integration used body-layer's radio client, radio HTTP server, aircraft API and
  audio-adapter with fake synthesis/playback. An on-frequency command reached the registered
  wingman and its reply played at quarter gain. Lua 5.1 syntax and launch script syntax passed.
- Roadmap tag vocabulary passed. Entry consistency reports the pre-existing dangling BL-B25 link.
  Live DCS cockpit readings and Windows playback remain unverified.
