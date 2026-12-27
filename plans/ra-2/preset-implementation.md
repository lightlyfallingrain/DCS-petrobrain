# RA-2 — Mission preset implementation

- Implementer verdict **READY FOR RECHECK** at `cfd130919ce23002ac3b68e0377191939203e1f9`. This batch supplies the mission-interpreter portion of E4. U1 scheduling and U2 acknowledgment and retuning belong to the body-layer and radio batches.
- Model-free mission upload, mission start, and keyed reading expose `radio_presets_hz` as canonical radio names mapped to cockpit channel numbers and integer Hz. JSON channel keys are strings. An empty map means no valid authored presets. Legacy routes backfill on mission start from the stored mission while preserving cached route fields. When the optional mission read or cache write fails, the cached route still returns, the mission start is announced, and its map remains absent or null.
- A loopback service fixture verified both radio mappings, channel zero, duplicate frequencies across presets, malformed entries, the route-ready response without a full reading, and a cached pre-upgrade route.
- Fresh and cached mission uploads and stored mission starts advance the current mission and run sequence before HTTP 200. The loopback test observes the key/run at response emission and reproduced the stale sequence before the fix. Error responses and the existing start log are preserved.
- Mission-interpreter format, lint, mypy and all seven focused HTTP cases passed. Fast checks passed with 460 passed and 4 skipped. The earlier baseline passed all 22 JavaScript tests. No live simulator checks were required.
- Next action is independent recheck of mission-start ordering and the RA-2 DoD checks.
