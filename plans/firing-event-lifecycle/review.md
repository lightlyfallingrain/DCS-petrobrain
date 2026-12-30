# Firing record review

Reviewer · dcdcc2930cc73c5288dfa95e83a69e588b576a06 · **APPROVED**

- The Hook retains excluded bursts for correlation and omits their wire updates. The boundary regression confirms an excluded successor no longer marks the earlier admitted burst as a hit. Unambiguous hits and the inclusive endpoint filter still pass.
- A mission transition retires the previous identifier. Replayed updates and acknowledgement tokens from that mission leave the replacement snapshot intact.
- Bounded reads rotate pending records and maintain FIFO final delivery with explicit acknowledgement. A saturated final queue leaves a slot for pending records. The regression and an independent sustained-backlog check both passed.

The aircraft firing tests passed 73 cases and the body aircraft-client tests passed 48. Lua 5.1 parsed the top-level Hook and both mission chunks. The correction leaves the normal body poll, class extraction, and legacy emitter, own-weapon, and clock paths intact. Live DCS timing and field availability remain unverified.

Next action is performance and security review.
