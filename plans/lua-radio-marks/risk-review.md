# Performance and security review

Performance & Security reviewed `876cddccc53e5c0cd4136398c49d58ff7d78c1e0` at handoff `91d246b71618b3875b7ed8d45a9aa4ac67cc53f8`. **NEEDS REVISION.**

## Performance — APPROVED

- Membership is leased and bounded by host, member and frequency counts. Wire bodies, retained transmissions, recall history, worker queues and pending readbacks are bounded. The crew poll does not perform radio HTTP I/O. The cockpit request serializes selection snapshots with a one-second socket timeout and does not hold the membership lock during I/O. Speech runs after releasing both locks.
- A deterministic blocked-callback check completed registration and reception while cockpit lookup and speech dispatch each waited. The new cockpit lookup is on the transmission path, including peer traffic. Its normal LAN latency and native DCS playback remain unmeasured.

## Security — NEEDS REVISION

- `run-scripts/run-radio.sh` exposes the configured radio service on the LAN. `radio/src/flight_radio/__main__.py` accepts caller-declared origins, and `body-layer/src/wingbrain/radio_client.py` admits new typed Player orders and peer/Petrovich rule commands from returned claims. The typed orders previously required the disabled-by-default local debug endpoint. Host labels identify routing subscriptions and are visible in service state. Preserve the local authority boundary through bounded, one-use Body records matched to successful service receipts, the originating mission and sender, and the original validated payload. Reject unmatched executable inputs for these new paths. Do not change the existing multi-machine topology or treat routing labels as credentials.
- `body-layer/src/wingbrain/radio_client.py` admits structured peer `TargetReport` rows despite having no supported peer report producer. `body-layer/src/wingbrain/contact_radio.py` can ingest the row and queue a readback without an authored match. Reject unsupported peer reports before they alter belief and preserve the existing Petrovich reporting path.

Offline verification passed 55 body radio tests, nine radio service tests and seven aircraft radio tests. The security findings use source inspection of listening defaults, admission, and belief ingestion. Next action is implementation and independent re-review of both findings.
