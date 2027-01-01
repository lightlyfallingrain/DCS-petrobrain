# AC-9 Mi-8 implementation

**Implementer · Ready for independent review · 559e57d7c6ebb21d51fa2bbe7109a849f8fbb363**

- The Mi-8 profile sends separate left and right trigger readings through the existing DCS PTT path. The collector supplies crew audio at full gain and a shared simulated flight channel while the Mi-8 cockpit feed is active. The radio worker discovers the channel asynchronously and registers wingmen without a Mi-24P preset.
- Export reconnects refresh both trigger and SPU-8 snapshots. Cockpit loss revokes Mi-8 speech paths, and session boundaries clear held triggers and panel state. Legacy Mi-24P messages still use the real SPU-8 and cockpit radio gates.
- Aircraft-layer and body-layer format, lint, type and collection checks passed. Focused tests passed in aircraft-layer (116), body-layer (103), audio-adapter DCS PTT (9) and the radio service (10). Changed Lua parsed in Lua 5.1 and the Export version parity check passed. The loopback tests exercise both channel gates, mock playback, a matching simulated flight reply and stale-session rejection.
- The owner chose Mi-8 first and approved bypassing the Mi-8 cockpit radio checks in BL-21. The software channel uses a single reserved 1 MHz routing address. Gazelle remains in AC-9 and Ka-50 remains in BL-23. Live right-seat PTT and end-to-end DCS audio were not tested.

Next action is independent review and full DoD checks.
