# WB-B12 performance and security review

Performance & Security · `249b5cfc4fcd02070b8e73fc17c01d0a1e256a95` · **NEEDS REVISION**

- **Performance needs revision.** The crew poll dispatches flare replies and `RecoveryRadio._release` calls `AircraftLayerClient.post_wingman_goal` synchronously. Each request inherits the default 2 s HTTP timeout against a default 1 s crew poll. Several valid requests drained together can also delay the 10 s guidance lease because these calls run serially. A synthetic batch of three valid requests with 50 ms presentation delays took 151 ms on the receiving thread. Keep presentation out of the crew poll, or demonstrate an aggregate bound below its budget, while preserving once-only submission, the modeled cue, and the radio report after ambiguous presentation.
- **Bounded observation cost.** Detection reuses the scan cadence and one rotating budget of 12 observer rays per batch. Fog rides the existing batch and does not add a bridge call. Identified tracks and flare cues age out, and stock and accepted releases are mission-scoped. The DCS command hook drains at most 20 datagrams per frame and caps accepted flare attempts per slot at eight.
- **Security approved.** Recovery uses a closed wire schema and consumes its exact local submission receipt bound to mission, radio epoch, sender, frequency and payload. The worker rechecks recipients and tuning, and cockpit hear metadata remains private to the origin host. Callsign authority and episode checks precede actions. The aircraft endpoint validates the existing numeric bounds and the four-color enum before the loopback Lua hook validates identity and idempotence. The existing trusted local radio and LAN aircraft API model remains in effect.

Focused checks passed 58 body, 10 radio and 85 aircraft tests plus Lua 5.1 syntax. The latency check used injected callback delays. Simulator presentation and live timing were unavailable.

Next action is to bound presentation latency, then independently recheck the change before DoD.
