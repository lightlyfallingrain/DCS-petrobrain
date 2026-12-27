# WB-12 radio contact sharing

- Role: Architect. Revision reviewed: `add908be8ce60c27f9a6b1e97c638900267b4b6b`.
- Verdict: design ready for alignment and owner review of the exchange below. No WB-11 or DCS runtime investigation dependency.

## Goal

Deliver E1–E4 in [alignment.md](alignment.md) in the single-player DCS game. An addressed wingman can fill a gap in its own belief using Petrovich's report, read back, and carry out the original order once. Use a single named contact or a contact representing a group per report.

```mermaid
sequenceDiagram
    actor Player
    participant Wingman
    participant Petrovich
    participant Radio
    Player->>Wingman: Original radio order
    Wingman-->>Player: No contact, request target data
    Player->>Petrovich: Send target data on ICS
    Petrovich->>Radio: Spoken report and estimated location
    Radio->>Wingman: Deliver to tuned receivers
    Wingman->>Wingman: Admit report into local belief
    Wingman-->>Player: Read back
    Wingman->>Wingman: Resume matching current order once
```

## Interfaces and state

1. **Request.** In `WingmanRadio` keep one pending original order per member identity. Capture the typed outcome of the scoped target lookup via `WingmanScope`/`rules.actions`, rather than parsing speech. Keep only a valid target order that could not resolve a contact (including a lost selected contact with a usable reference). Malformed, ambiguous or missing references retain their existing clarification. Keep the original action and weapon slots plus the reference needed to match the requested target in the player's order-time frame. Play the request through the existing per-wingman readback scheduler. A new task or explicit abort for that member supersedes the pending order. Mission, member replacement, radio epoch, and a bounded request lifetime invalidate it. Reuse an existing appropriate exchange lifetime if available, otherwise make the deadline a bounded body-layer tunable.
2. **Transmit.** Add a deterministic ICS rule for sharing Petrovich's selected or explicitly named known contact. Use the existing target resolver and resolve ambiguity before enqueue. Include a closed target-report payload with estimated position, uncertainty, specific classification only as believed, source age, and an opaque report key. Refuse when no fresh report is available. Extend `RadioWorker`'s outbound queue with this typed call. Add a Petrovich sender role to the radio service that uses the same transmitting cockpit frequency lookup as the player and the existing audio-adapter default voice over that frequency. Keep player mic calls and wingman voice routing intact. Reuse audio correlation to serialize report playback and readbacks.
3. **Receive.** Extend the typed radio decode for the Petrovich report and reuse the service audience and worker's current mission/member/frequency checks. Validate bounded payloads and deduplicate by report key. Admit a radio-sourced estimate through a checked belief boundary in `belief/percept.py` and `ContactStore`'s existing association path. Preserve report age, uncertainty and provenance. Repeat reports of the same estimate must avoid inflating confidence. Keep DCS identities, names and truth out of the wire and the stores. A receiver can update belief even when it has no pending order.
4. **Resume.** WB-10's `Wingbrain.target_objects` requires a perception-to-object binding. For a report authored in the same body process, a bounded, mission-scoped registry keyed by the opaque report ID can resolve the contributing Petrovich observation keys to the already-existing perception index. Keep this binding at the simulator execution boundary as an `ObjectIdIndex` for the newly admitted radio observation, with the same freshness and live-member checks. Do not locate DCS targets by scanning truth around the reported coordinates. Bind only the contact actually admitted from the matching report. For a current request, require the report to resolve the original referent unambiguously using its saved frame. On readback playback completion, recheck report/order/member validity, consume the pending order once and submit the original action via the existing selected-contact command path, preserving its weapon if any. If the readback fails or times out, or the execution binding is unavailable, the contact may remain in belief and no deferred action runs.

## Verification

- Exercise the actual ICS rule, worker, loopback radio service, and receiver with mocked audio completion. Verify selected frequency and Petrovich voice, tuned audiences, independent belief updates, readback order and exact original action once after completion.
- Cover independent miss/hit on one call, a proactive report, ambiguous/wrong contacts, unchanged older selection after a failed lookup, saved frame after ownship movement, malformed and stale reports, duplicate delivery, wrong frequency, aircraft/mission/epoch replacement, intervening task or abort, dropped readback, and loss of the execution binding. Verify neither the wire nor the store gains simulator identity.
- Run body-layer and radio `subproject-checks.sh … --verify` and their full suites. Check generated defaults if tunables changed. No live flight check is agreed.

## Decisions Requiring User Input

- **U1** — Follow-through after receiving requested contact data. **Answered** — Resume the original order after the readback. The matching, current-order, and completion checks implement E4.
- **U2** — Sequencing with WB-11. **Answered** — WB-12 can precede line-of-sight detection. The report enters the receiver's belief through radio provenance independently of visual detection.

Next: owner reviews the exchange diagram and Goal Aligner checks E1–E4 against this design.
