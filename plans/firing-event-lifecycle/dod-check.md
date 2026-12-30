# Firing record completion

DoD · 77bfdf397103dc1476231357bdaba55a7d0c5f3b · **PASSED**

- AC-B25 covers bursts and individual shots for every side when either endpoint is within the existing 10 km horizontal bubble. The Lua fixture covers simultaneous launches, the inclusive boundary, exclusion outside the bubble, and both endpoint classes. The Hook header and block comments were condensed.
- The collector groups records by DCS initiator ID and preserves the requested fields, including unknowns. Tests cover late hit attribution, pending-page rotation, retired mission packets and acknowledgement. An independent real HTTP loopback from the body client to the collector verified both classes, pending retention, a late hit and final release after acknowledgement.
- The normal crew poll reads the feed alongside the existing firing summary. The new data stops at the read and acknowledgement. The correctness and performance/security reviews approve the resolved fixes. The existing emitter, own-weapon and clock paths remain in service.

Both affected subprojects passed Ruff format and lint checks and strict mypy. Aircraft-layer full suite had 2,500 passes, six skips and 12 expected failures. Body-layer full suite had 5,307 passes and four expected failures. The Hook and both embedded mission chunks passed Lua 5.1 syntax checks. The integration diff passed `git diff --check`.

Live DCS timing and field availability remain unverified. A false hit flag means no correlated hit was observed. Misses cannot be confirmed from silence. The collector allows ten mission seconds after the end for late hits. The body read and acknowledgement share a nominal 100 ms socket budget with per-operation socket timeout semantics.

Next action is merge into main and close AC-B25. BL-B185 remains pending.
