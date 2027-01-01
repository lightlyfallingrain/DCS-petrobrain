# AC-9 Mi-8 first batch

**Architect · Ready for implementation · 3ff26b00be4590f4d3c21e1c1f9ffe339eff7b6f**

## Goal and scope

Deliver intercom and simulated flight-radio speech with the Mi-8's DCS VOIP bindings in either seat. Preserve Mi-24P SPU-8, cockpit radio paths and trigger behavior. [Alignment](alignment.md) defines the player outcomes. Gazelle, Ka-50, and Mi-8 cockpit radio or SPU-7 integration are separate.

## Design

1. **Trigger observations.** Add arguments 182 and 225 to the Mi-8 aircraft profile and reuse the per-frame, change-gated `ptt_ics.lua` reader. Send the explicit Mi-8 profile type with its PTT sample. Existing untagged samples retain Mi-24P semantics. Keep `/ptt/state` booleans and existing thresholds, channel latch and hold consumers. Use one current PTT snapshot for each response.
2. **Intercom.** Use the valid Mi-8 PTT source as evidence of an active cockpit. Allow both intercom capture and crew playback at the existing default gain for that source. Continue applying the real SPU-8 gate and gain for Mi-24P. Keep `/spu8/state` as measured panel telemetry. Both production consumers need wiring: `api/server.py` gates capture and `collector/__main__.py` supplies the dequeue-time playback gate.
3. **Simulated radio.** Expose a single software flight channel through the existing aircraft `RadioState` transmit and receive paths, with an explicit simulated radio name, a reserved positive integer Hz value defined once in aircraft-layer, and unity receive gain. Derive availability from the same current Mi-8 PTT source as intercom. Use that effective snapshot for both `/radio/state` and the playback worker's existing frequency check. Preserve the response fields and Mi-24P startup preset behavior. Radio service and audio-adapter can route and play this existing contract unchanged.
4. **Flight membership.** `runtime/route_read.py` exports presets only for Mi-24P, and `RadioWorker.poll` cannot register new wingmen without an initial frequency. For the latched Mi-8 only, let the existing asynchronous radio worker read the tagged virtual transmit path from aircraft-layer and use its frequency as the initial roster value. Cache the resolved value for the current mission sequence and receipt, retry while unavailable with the existing worker cadence, and apply results only to the same current roster session. Clear on mission change. Keep member identity, tuning, and registration guards. Existing real-aircraft bootstrap, retune rules and frequency matching remain in effect. This path requires the usual radio service, with no Mi-24P preset or extra binding.

## Lifecycle

`aircraft.lua` resolves the DCS type from `LoGetSelfData().Name` at Export start and latches its profile until Export stop. Tag only genuine mapped Mi-8 trigger observations. Revoke active Mi-8 PTT state when the cockpit argument feed becomes unavailable, and fail closed on a known conflicting current ownship type if the simulator exposes one in the same session. Preserve the existing mission-latched profile policy. Clear PTT and SPU-8 caches on the Export version marker and TCP disconnect alongside existing radio housekeeping. Force a PTT and SPU-8 snapshot on connect/reconnect even if the arguments did not move. The producer uses loopback TCP. Keep change-driven state valid while connected and readable without an idle timer based on model time. Bump both Export version constants together.

## Verification

- Lua profile tests exercise Mi-8 left and right release/ICS/radio, opposite seat idle, duplicate suppression, loss and reconnect. Verify the Mi-24P profile and SPU-8 actions.
- Exercise the production collector and HTTP paths. Check the existing audio-adapter and body-layer consumers, both intercom gates, synthetic radio transmission and audible matching reply, and rejection of mismatched frequencies. Check separate Export sessions for Mi-8, Mi-24P and unsupported aircraft, including a disconnect while held.
- Check actual Mi-8 worker registration without presets and no stale mission reuse. Run affected checks and Lua syntax verification. The left-seat input values have prior live evidence. Right-seat VOIP and end-to-end live audio remain unverified in this workspace.

## Decisions Requiring User Input

**Answered.**

- **U1** Deliver the Mi-8 first using its DCS VOIP bindings for crew intercom and simulated flight radio.
- **U2** Use a simulated radio path for Mi-8 transmission and playback regardless of cockpit radio settings, as agreed in [BL-21](../../body-layer/ROADMAP/BL-21.md).
- **U3** In the later Gazelle batch, support joystick buttons 1–32 in both seats and allow a Petrobrain restart after rebinding.

Next action is implementation and independent review of capture, playback and registration.
