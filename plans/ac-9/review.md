# AC-9 Mi-8 implementation review

**Reviewer · APPROVED · 5754017c06d22b22e6cbb49678f3d1fd149c8d3a**

- U1 covers the Mi-8's DCS trigger mappings for intercom and simulated flight. U2 covers radio transmission and playback independent of cockpit settings, as agreed in BL-21. U3 assigns the accepted joystick and rebinding scope to the later Gazelle batch. The implementation report accounts for all three IDs, and `accepted-items-ledger.sh plans/ac-9` confirms coverage. The prior ledger run without IDs returned 0 and reported that it had nothing to check mechanically.
- The typed Mi-8 trigger feeds the existing PTT consumers. The collector provides the same Mi-8 intercom availability for capture and playback. The radio worker reads the software route asynchronously and registers the flight without presets. The collector resets PTT and SPU-8 at session boundaries, and a late frequency read cannot seed a different mission receipt. Mi-24P retains its measured intercom and radio paths.
- At `adf13fdc110f8688e2a0fc5e5959060cd6649f4e`, independent verification passed aircraft-layer format, lint, types, collection and 116 tests, and body-layer format, lint, types, collection and 103 tests. DCS PTT tests (9), radio service tests (10), Lua 5.1 syntax and diff whitespace checks passed. The revision under approval adds the accept-recovery test correction and review metadata. Production code is identical to the earlier reviewed revision.
- The accept-recovery test now verifies ingestion while the recovered connection is open and verifies the cache is empty after closing the client and joining the collector. It retains the ERROR log and thread shutdown assertions. Independent aircraft format, lint, types, collection and 31 focused tests passed, including accept recovery and PTT. The diff whitespace check passed.
- Right-seat behavior and end-to-end live sound remain unverified in DCS. The body console still consults measured SPU-8 for its existing deferred announcements, such as the briefing-ready notice. This is separate from direct crew exchanges.
- The `main` advance to `0642e5c7d70ffdb19efbba6d4c192f623137bfd0` contains unrelated Git-gate changes. The implementation and review use their common baseline `ee0100b8c0986cb8e186ba23cf66da310935cee6`.

Next action is to rerun DoD on the corrected test revision.
