# Firing record performance and security

Performance and Security · fe011f3ff0e6d660b4cd9ee4e133a0cc6f03ece3 · **NEEDS REVISION**

## Performance

**Needs revision.** The observational read and acknowledgement run synchronously before own-weapon processing and later effectors in the one-second crew poll. Each request inherits the default two-second HTTP timeout. In a loopback check, the existing firing summary returned in 20 ms while a delayed record response blocked the added call for 2.005 s. A delayed acknowledgement can also stall the same poll after a successful read. Bound the total firing-record read budget to a small fraction of a tick or move it off the crew poll, preserving retry and acknowledgement semantics. Cover a slow response and keep successful readback in the normal body-layer path. See `body.py` at the firing summary call and `aircraft_client.py` at `read_firing_records`.

The collector bounds each page at 128 records and settles due entries from a deadline heap. Synthetic local checks measured 0.71 ms average to snapshot and JSON-encode a 128-record page with 10,000 retained records, and 19.2 ms to settle all 10,000 at once. Pending records without known ends and unread finals grow with mission volume until resolution or mission reset, consistent with the retention requirement. Lua fallback hit correlation scans recently superseded bursts across initiators. An isolated Lua fixture took 1.5 ms for 200 unmatched hits with 100 recent bursts and 12 ms with 1,000. The fixture establishes scaling, with live frame cost and mission event volume still unverified.

## Security

**Approved for the current private-LAN deployment.** The Lua feed reuses loopback UDP and bounds wire entries. The API bounds acknowledgement body size, token count and token shape. Only final records have tokens, and stale tokens cannot release a new mission's records. The API follows the existing LAN trust model. Any authorized peer that reads a final record's token can acknowledge it. The path only changes collector retention and does not issue simulator commands or feed crew belief.

The three focused firing-record tests passed. Next action is to revise crew-poll latency and recheck this verdict before DoD.
