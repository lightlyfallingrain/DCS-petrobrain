# Firing record review

Reviewer · dcdcc2930cc73c5288dfa95e83a69e588b576a06 · **APPROVED**

- The Hook retains excluded bursts for correlation and omits their wire updates. The boundary regression confirms an excluded successor no longer marks the earlier admitted burst as a hit. Unambiguous hits and the inclusive endpoint filter still pass.
- A mission transition retires the previous identifier. Replayed updates and acknowledgement tokens from that mission leave the replacement snapshot intact.
- Bounded reads rotate pending records and maintain FIFO final delivery with explicit acknowledgement. A saturated final queue leaves a slot for pending records. The regression and an independent sustained-backlog check both passed.

The aircraft firing tests passed 73 cases and the body aircraft-client tests passed 48. Lua 5.1 parsed the top-level Hook and both mission chunks. The correction leaves the normal body poll, class extraction, and legacy emitter, own-weapon, and clock paths intact. Live DCS timing and field availability remain unverified.

## Crew-poll latency follow-up

Reviewer · 1119e936e547da8296535ec1325d39cc9f383ade · **APPROVED**

The firing-record GET uses the smaller of 100 ms and the configured socket timeout. The ACK uses the time left after retrieval and validation. An exhausted budget leaves the record available and a timed-out ACK can be retried if the collector still retains it. The crew poll continues using the existing summary timeout and calls the new endpoint only when the collector advertises it.

All 50 aircraft-client tests passed, including loopback stalls for both operations. An independent check exercised a shorter configured timeout, a deferred ACK after budget exhaustion, and a repeated ACK after a timeout. Python applies socket timeouts per blocking operation, so a response streaming partial data can exceed the nominal budget.

Next action is performance and security recheck.
