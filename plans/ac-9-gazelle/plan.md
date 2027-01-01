# AC-9 Gazelle PTT

**Architect · Ready for implementation · f1f19cf37c0c18a66c13a101aaea951d972266f3**

## Goal and scope

The active Gazelle pilot or copilot profile supplies the player's existing Intercom1 and Main VOIP joystick assignments. Crew intercom and simulated flight radio support speaking and hearing replies, with the radio independent of cockpit tuning. Preserve Mi-8 and Mi-24P speech. Gazelle flight controls, gunner, cockpit radio integration and Ka-50 remain outside this batch. [Alignment](alignment.md) and [evidence](investigator.md) define the outcomes and evidence limits.

## Design

1. **Seat observation.** Add a small Gazelle path in Export's existing PTT module. For the verified flyable types SA342M, SA342L and SA342Minigun, emit ownship type, model time and native `LoGetPlayerSeat()` via the existing TCP connection. Use 0 for Pilot and 1 for Copilot. Send seat changes and a small wall-clock heartbeat even when model time is unchanged, with explicit withdrawal on unknown seat or ownship loss. Reannounce after reconnect, expire missing heartbeats by local monotonic time, and invalidate on Export session marker or disconnect. Keep this path independent of flight equipment and camera geometry. Bump both Export version constants.
2. **Saved profiles.** Use the local Windows Saved Games known folder. Export may advertise only the bounded DCS profile leaf derived from `lfs.writedir()`. Validate a single conventional `DCS` or `DCS.<suffix>` name and use only the fixed `Config/Input/SA342 Pilot/joystick` and `SA342 Copilot/joystick` directories under that root. Support a local collector `--dcs-saved-games` override for custom roots. Resolve paths under the selected root, reject escaping links, read only ordinary size-limited `<device> {GUID}.diff.lua` files, and bound directory scanning. Bindings are read-only, cached for the running profile, with restart supported after rebinding.
3. **Input identification.** Parse the generated Lua table as bounded data. Use the 1757 and 1731 command tokens in `keyDiffs` signatures, with the exact documented command names usable when a signature does not identify a command. Reject contradictory identities. Read only plain saved `added` assignments for `JOY_BTN1`–`JOY_BTN32`, accounting for matching removals, and reject modifier chords and conflicts for the affected buttons. Device GUIDs identify saved instances. WinMM exposes a slot and model label, so require a unique label match on both sides, using the slot OEM name and checking the reported button count. Refuse ambiguous instances, missing devices and unknown assignments independently of valid bindings. Never assume an installed default from a saved diff.
4. **PTT ownership and lifecycle.** A bounded Windows-only aircraft-layer poller owns Gazelle joystick reads and immutable results. File and WinMM I/O stay off Export ingest and HTTP handlers. Ingest owns the current seat/session and clears it on loss. Publish only results matching the current, fresh context, invalidate stale results if polling stalls, and keep Mi-8 and Mi-24P cockpit observations on their existing path. Read each mapped device once per poll. Gate capture on a verified foreground DCS process via the window owner with query-only access, not a title guess. On focus, seat, session or device loss, release and require a neutral sample before affected buttons can rearm. Treat opposing channels pressed together as ambiguous until neutral. Limit discovery retry and log unavailable conditions on transition.
5. **Existing speech pipeline.** Serve Gazelle's two independent booleans through `/ptt/state` with active seat diagnostics and a Gazelle-only capture continuity token. Advance continuity on interrupted capture or context changes so `DcsPTT` can drop a clip instead of finalizing or relabelling it as a valid release. Keep existing capture behavior for legacy samples and use the existing body hold path. A fresh supported cockpit can hear crew at default gain and use the software flight channel before any button press, independently of joystick availability or focus. Reuse the Mi-8 simulated frequency with a Gazelle route label, and extend the existing body worker eligibility and route-label recognition. Keep frequency matching and Mi-24P physical gates.

## Verification

- Use synthetic saved files with opposite assignments between seats, malformed and unsupported input, stale or identical device labels, and buttons 1 and 32. Verify valid independent mappings stay usable.
- Stub Lua seat changes and withdrawal for all supported types. Test the Windows adapter against stand-ins for foreground focus, registry and WinMM. Exercise freshness, disconnect/reconnect, stale poll races, focus loss and neutral rearming. Confirm an interrupted recording is dropped without ending the capture service.
- Through normal collector, audio and body entry points, verify both Gazelle seats, crew playback before first press, distinct ICS and radio, routine hold and release, and a matching flight reply without presets. Retain Mi-8 and Mi-24P regressions. Run affected checks and Lua syntax verification.
- Live Saved Games signatures, native device reads, focus/VR, seat transitions, pause and audible DCS conversation remain unverified in this workspace.

## Decisions Requiring User Input

**Answered.**

- **U1** Deliver Gazelle crew intercom and simulated flight radio using DCS's own VOIP assignments in both seats.
- **U2** Support saved joystick buttons 1–32 with a Petrobrain restart allowed after rebinding.

Next action is goal alignment of the design, then implementation and independent review.
