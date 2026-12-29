# Collector mission recovery risk review

Performance and Security reviewed `eed898fd2158cbe2259be6efacbcfe31f1989dbf`. **APPROVED.**

- **Performance approved.** The collector requests missing state at most once per second. The hook coalesces requests in its bounded command drain and scans the retained roster on demand. Known replay sequences skip mission-file resolution and retain receipt times. The amendment adds a Boolean to recovered events and a constant-time check to body-layer's initial adoption path.
- **Security approved.** The recovery request uses the existing loopback bridge and selects a fixed read-only Lua chunk. Replies use the existing collector destination, bounded datagrams, and validators. Duplicate and older replay cannot overwrite known roster or stop state. Only a literal JSON true marks an event as recovered. Body-layer uses that provenance solely for first-event adoption without startup actions, and still handles established sequences through its existing comparison.
- Independently passed three aircraft receiver tests and five body-layer mission-adoption tests on the combined revision, plus Lua 5.1 parsing and Git whitespace checks. The already-approved status freshness change remains independent. Live DCS pause behaviour was outside this verification.

Next action is independent Definition of Done verification.
