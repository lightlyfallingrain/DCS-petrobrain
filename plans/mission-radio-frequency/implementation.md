# Wingman radio startup

Implementer verified code revision `8394f3c8`. **READY FOR REVIEW**.

- **U1 delivered.** Body-layer takes the starting frequency from the current Mission Interpreter briefing's Mi-24 R-863 cockpit channel 0 preset. `--radio-url` enables the service on its own. The setup guide names the mission dependency and cockpit preset.
- An empty tuned roster waits for the preset and warns once per waiting period when wingmen are present. Calls made before any wingman joins are discarded at enqueue. Existing members preserve acknowledged channel changes within a mission. A new mission clears prior tuning and pending calls.
- Focused radio, retune, mark and contact integration tests passed (43). New loopback tests cover the waiting diagnostic, delayed registration, the first check-in, prevention of replay and different presets across consecutive missions. Body-layer format, lint, type checks and smoke collection passed. Radio checks and its full suite passed (6). CLI help lists `--radio-url` and omits the removed option. Parsing `--radio-url` alone was verified via `--print-tuning`.
- Body-layer selected and full test suites are running. Confirm their results at DoD. Live verification was outside the agreed scope.

Next action is independent review of `8394f3c8`.
