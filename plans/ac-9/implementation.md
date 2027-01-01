# AC-9 Mi-8 implementation

**Implementer · Ready for independent review · bc6b19c98832e294cdb609cc26fd478bf24e6603**

- **U1 delivered.** The Mi-8 profile sends separate left and right trigger readings through the existing DCS PTT path for crew intercom and simulated flight radio.
- **U2 delivered.** The collector supplies crew audio at full gain and a shared simulated flight channel while the Mi-8 cockpit feed is active. The software channel uses a reserved 1 MHz routing address. The radio worker discovers the channel asynchronously and registers wingmen without a Mi-24P preset.
- **U3 deferred.** The approved joystick scope is recorded in the [Gazelle batch of AC-9](../../aircraft-layer/ROADMAP/AC-9.md#gazelle). Ka-50 remains in BL-23.
- Export reconnects refresh both trigger and SPU-8 snapshots. Cockpit loss revokes Mi-8 speech paths, and session boundaries clear held triggers and panel state. Legacy Mi-24P messages still use the real SPU-8 and cockpit radio gates.
- Aircraft-layer and body-layer format, lint, type and collection checks passed. Focused tests passed in aircraft-layer (116), body-layer (103), audio-adapter DCS PTT (9) and the radio service (10). Changed Lua parsed in Lua 5.1 and the Export version parity check passed. The loopback tests exercise both channel gates, mock playback, a matching simulated flight reply and stale-session rejection.
- The accept-recovery test now verifies PTT ingestion while the recovered connection is open and cache clearing after it disconnects. Both tests in `test_collector_server_accept_errors.py` passed, along with format, lint and whitespace checks for the test change.
- Live right-seat PTT and end-to-end DCS audio were not tested.

Next action is independent review and full DoD checks.
