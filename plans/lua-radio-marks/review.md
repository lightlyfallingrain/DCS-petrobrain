# Lua radio review

Reviewer assessed receipt repair `63863ba7081e17b2ee3d3cae6aed4297e1245b23` at handoff `c2b920e1ee21ede8fa3757f635f445b9de82d55b`. **APPROVED.**

- E1–E4 / U1–U2. Lua uses the stored fractional coordinate to derive the transmitted snail grid. Bootstrap requires a Mi-24 profile, and offers match both the mission sequence and its receipt. Radio admission is separate from the player's audio path.
- E5 / U3. Debug and rule commands reach wingmen through radio reception. Formation queries retain their existing scope. Direct mutation outside reception requires the rule's own wingman, including self-directed formation assignments. Whole-flight effects require whole-flight admission.
- E6 / U3. Peer commands require the service to confirm membership. The worker checks that the current roster still matches the polled roster and supplies the sender's expected frequency. The service rejects a mismatch. The loopback regression verifies the old-frequency command is dropped during failed registration and a subsequent call reaches the properly tuned peer.
- E7 / U3. Accepted data and readback continuations remain independent of successful local playback, with sender identity controlling whether audio is eligible.

- Receipt provenance / U3. Debug Player orders and Petrovich or peer rule commands consume a bounded one-use receipt matched to the successful service response, current mission and epoch, sequence, sender, frequency, speech and original payload. Mission and epoch changes clear pending receipts. Unsupported peer structured reports are discarded before contact handling. Existing spoken Player and Petrovich report paths retain their prior admission contracts.

Independent receipt verification passed 150 focused body-layer tests and nine radio tests. Loopback covered legitimate peer, Petrovich and debug sends. Synthetic coverage rejected missing, changed, repeated and stale receipts and unsupported peer contact reports. Earlier independent changed-file checks apply to unchanged paths. The two view-capture probes inherited from main fall outside this review. No live DCS check ran.

No outstanding correctness findings. Next action is independent risk and DoD verification.
