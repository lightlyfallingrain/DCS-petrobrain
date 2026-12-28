# WB-B8 performance and security review

Performance and Security reviewed revision `bf4ab7149a989a136671e14f9d83f97b41c41657`. Verdict **APPROVED**. No required findings.

- **Performance approved.** The existing one-second telemetry poll adds one protected orientation read per eligible roster wingman, capped at 16. The optional companion is dropped first if the datagram would exceed the existing limit. The scan does one profile lookup per scan and rotates candidates only after range and heading checks. A local benchmark of 1,000 in-range candidates per scan with deterministic misses measured median scan time of 2.18 ms versus 0.58 ms on the pre-change revision. The mask adds no sightline requests.
- **Security approved.** The companion uses the existing loopback receiver and data-only parsing. Size, row count, names, duplicates and angle bounds are validated independently of legacy fields. Body-layer checks current mission, roster name, timestamp skew and receipt before using a pose. The Lua-to-receiver telemetry test and all 25 Wingbrain sightline cases passed, including malformed companions, old feeds and stale or invalid attitudes.

Live DCS bridge cost was outside offline verification. Next action is DoD full checks.
