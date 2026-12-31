# Definition of done

DoD independently verified combined revision `9e4e2598e7528febe95794a9c44a0cf8de7536f9` against main `de14131c5553f66f11624c6e43119c6660783566` and scan code `6dc6214d77f8f74bd40c54780eff775dc2d398a4`. **FAILED for integration pending the inherited command-map correction.** Runtime verification passed.

- **U2.** The action registry and shipped callers use coordinate navigation and marking, playback-completion tuning, and the unified formation setter. Immediate delivery retains native radio scope and acknowledgment. Default delivery remains queued. Mode 1 retains per-wingman offsets. The scheduler retains transmission accounting. Registry inspection confirmed removal of the six cleanup actions and five directional scan aliases. The Lua API guide explains migration. BL-B167 and WB-B3 describe the supported commands and paths.
- **Combined runtime.** The scan rules use checked angular and HUD bounds, with the ground-point scan available. Navigation retains exact coordinates, offset provenance and named arrival. Formation and radio tests cover recipient scope and completed playback. The combined reviewer and risk approvals are on record.
- **Independent checks.** Body-layer format, lint and types passed. The full body-layer suite passed 5,431 tests with one skip and four expected failures. Radio format, lint, types and all eight tests passed. All 14 shipped Lua files passed. Exported registrations match the adapter fixture byte for byte. The command-map stamp, acceptance ledger and diff checks passed.
- **Documentation blocker.** The Search card omitted the 5° increment for spoken bearings. The parser still accepts 320° and rejects 317°. Restore the increment in the command map, then verify the exact combined revision. The tests used offline fixtures. Live DCS was outside this verification.

Next action is re-verification after the scan documentation correction reaches the combined branch.
