# Firing record performance and security

Performance and Security · e526934c9ad0750f258f931a7db9f1f624908dab · **APPROVED**

## Performance

**Approved.** The firing-record read starts a budget of at most 100 ms, and the acknowledgement uses the remaining budget after validation. With the actual collector HTTP server and a delayed record operation, GET returned a timeout after 100.4 ms and POST after 102.5 ms. Retrying through the actual body client read and released the final record. The timeout is a per-socket-operation bound, so a response streaming partial data can exceed the nominal budget. The collector writes bounded JSON responses in one write. Server-side broken-pipe logs are possible when a response arrives after the client disconnects.

The collector bounds each page at 128 records and settles due entries from a deadline heap. Synthetic local checks measured 0.71 ms average to snapshot and JSON-encode a 128-record page with 10,000 retained records, and 19.2 ms to settle all 10,000 at once. Pending records without known ends and unread finals grow with mission volume until resolution or mission reset, consistent with the retention requirement. Lua fallback hit correlation scans recently superseded bursts across initiators. An isolated Lua fixture took 1.5 ms for 200 unmatched hits with 100 recent bursts and 12 ms with 1,000. The fixture establishes scaling, with live frame cost and mission event volume still unverified.

## Security

**Approved for the current private-LAN deployment.** The Lua feed reuses loopback UDP and bounds wire entries. The API bounds acknowledgement body size, token count and token shape. Only final records have tokens, and stale tokens cannot release a new mission's records. The API follows the existing LAN trust model. Any authorized peer that reads a final record's token can acknowledge it. The path only changes collector retention and does not issue simulator commands or feed crew belief.

All 50 aircraft-client tests and three focused firing-record tests passed. Next action is DoD verification.
