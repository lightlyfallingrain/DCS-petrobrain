# Performance and security review

Performance & Security reviewed `63863ba7081e17b2ee3d3cae6aed4297e1245b23` at handoff `15455be44787c75ceb39ced48a80937eb16a3751`. **APPROVED.**

## Performance — APPROVED

- Membership is leased and bounded by host, member and frequency counts. Wire bodies, retained transmissions, recall history, worker queues and pending readbacks are bounded. The receipt store retains at most 128 entries and prunes them at the receive cursor. Receipt matching runs on the radio worker outside the crew poll.
- A deterministic blocked-callback check completed registration and reception while cockpit lookup and speech dispatch each waited. The one-second cockpit socket timeout remains on the transmission path, including peer traffic. The membership lock is released during cockpit I/O, and speech runs after both locks release. Live LAN latency and native DCS playback remain unmeasured.

## Security — APPROVED

- New executable debug Player orders and Petrovich or peer rule commands require a Body receipt for a successful transmission to the configured radio service. Admission binds the current mission and service epoch, sequence, sender, frequency, speech and original validated payload. The worker consumes the receipt once, clears them at mission or epoch changes, and retains the current recipient checks. Caller-declared routing labels alone confer no new command authority. The configured service and its HTTP transport retain their existing trust assumptions.
- Structured peer reports are rejected before `ContactRadio` can ingest them. Existing Petrovich reports and spoken Player commands keep their prior handling.

Independent verification passed 33 body radio tests and nine radio service tests on the receipt revision. Those tests cover regular loopback sends, missing, changed, duplicated and stale receipts, and peer report rejection. The earlier lock check and seven aircraft radio tests apply to unchanged paths. The two view-capture probes inherited from main fall outside this review. No live DCS check ran. Next action is DoD verification.
