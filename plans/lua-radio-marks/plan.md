# Lua mark calls and player radio registration

Architect reviewed `b788bf155b9b5f2c0314b488ae033063411a2b4e`. **READY FOR IMPLEMENTATION.**
Petrobrain is a single-player DCS World flight-simulation video game add-on. No real hardware is controlled.

## Goal and acceptance

Implement E1–E4 in [alignment.md](alignment.md). Exercise the shipped spoken rule through an actual loopback radio service. After a successful intercom “Copy,” an addressed wingman on the transmit frequency stores the mark's snail cell and queues a readback. An unavailable or muted player receive path, or a failed local radio playback, leaves wingman reception independent. A failed/interrupted voiced intercom acknowledgment still cancels its pending send.

## Design

1. **Lua owns the command.** In `marks.lua` validate slots, use `mark.get(index)` and `p.coord:snail(3)`, resolve the address through checked `radio.mark_address(recipient)`, and build the spoken call and the existing `{kind="mark", index, snail, addressee}` payload in Lua. Reuse shared callsign and phonetic/snail formatting via narrow checked helpers. Lua says “Copy.” after successful staging. Replace `mark.send_to` with `radio.transmit({speech, data})` backed by a trusted wrapper that extracts typed scalar fields and rejects other schemas. Validate/cap speech, revalidate `MarkReport` and addressee, retain current error lines and optional capability handling. Callsign resolution/preflight has no transmission side effect.
2. **Body-layer commits and receives.** Reuse the current speech-dispatch staging and ICS completion correlation. Bind the staged send to this dispatch’s successful acknowledgment, retain queue/expiry/session/member identity checks and drop stale sends. Carry Lua's speech and report through the existing worker. Match its bounded pending transmission to a valid radio reception by correlation, epoch and report, then deliver to its current eligible recipients once. Remove the additional local radio playback prerequisite for marking. Keep `WingmanReplies` for readbacks. The worker's transmit request already queues Petrovich's radio speech before its subsequent receive poll, so readback enqueue follows that attempt even when playback is skipped.
3. **Cockpit publishes effective paths.** Add pilot argument 456 and operator argument 660 to the change-driven Mi-24 profile. The cockpit dump identifies each as its seat's ICS/Radio control and SRS treats high as intercom hot mic. Use that polarity for the approved simulated routing and fail closed on invalid or transitional positions. Keep selected powered radio frequency and existing seat×radio gain resolution. Expose a distinct first-sample state for a new Export session. Clear on version handshake and disconnect, and distinguish explicit off/disconnected from awaiting initial telemetry. Bump the export wire version.
4. **Radio owns player membership.** Reconcile a reserved player registration atomically from the cockpit snapshot before transmission routing and state inspection. Petrovich transmits through the same selected cockpit path. Use the existing roster worker and membership lease to supply the current mission’s R-863 channel 0 startup default, independent of whether wingmen are present. Apply it only while awaiting the first cockpit sample for that session. Explicit off and telemetry failure clear eligibility. Serialize snapshot reconciliation to avoid stale concurrent overwrites. Model a bounded collection of frequencies per unit, preserving existing singleton registration clients. Select at most one transmit frequency and one cockpit receive path today. Volume affects playback eligibility/gain only. Gate player-bound synthesis by the corresponding receive path, including Petrovich's local radio monitor. Keep the aircraft playback-time gate to catch queued audio after a retune or mute. Avoid enqueuing a player ring delivery through the wingman polling path.

## Verification

- Cover Lua refusal and successful staging, intercom interruption, muted/failed radio audio with mark delivery, stale mission and member replacement, and one/flight address and readback order.
- Cover channel-0 initialization and transition to explicit cockpit state, both seat selectors, ICS, power, zero gain, inactive retune and equal radio frequencies, lease/reset and replacement of frequency collections.
- Run body-layer, radio and aircraft-layer checks and full suites, plus Lua 5.1 syntax checks for changed export files. Report the simulated cockpit results and any live DCS limitation.

## Decisions Requiring User Input

- **U1 Answered.** User approved Lua composition, radio-managed membership/playback, channel-0 bootstrap and delivery independent of player radio playback.
- **U2 Answered.** Apply ICS/Radio gating as requested. Seat mappings are supported by the [cockpit dump](../../aircraft-layer/research/mi24p-command-surface.md#L2392) and polarity by [DCS-SRS](https://github.com/ciribob/DCS-SimpleRadioStandalone/blob/master/Scripts/DCS-SRS/Scripts/DCS-SRS-Modules/Mi24P.lua). Native routing remains unverified.

Next action is implementation at this revision.
