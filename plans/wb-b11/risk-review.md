# Performance and security review

Performance & Security · 13d942efa8a64bf67f8de80cb382ec9eab9392fc · **NEEDS REVISION**

**Performance: needs revision.** Formation uses one steering bridge per model second and up to three follower slots. Waypoint changes have distance and command thresholds. An expired follow lease can keep replacing waypoints if its release bridge fails once and another aircraft still has steering active. The hook discards the outer lease before confirming release, while the mission-side steering table still contains the follower. Reproduced in the Lua harness with Two following One, Four flying independently, and one temporary bridge failure during release of Two. Two received new tasks on the expiry frame and again after the bridge recovered. Keep release retryable and exclude expired entries from steering while release is pending. Exercise a transient bridge failure with another active goal.

**Defensive security: approved.** The HTTP schema and Lua hook bound signed offsets to ±3,000 m, restrict leader/follower pairs, and convert formation names to fixed integer codes before interpolation. The existing loopback listener, per-frame datagram cap, and sequence guard apply. Guidance checks live group membership and finite geometry and clamps speed and altitude before task construction. No new listener or dependency.

The focused hook and schema suite passed 113 tests. The release failure above was reproduced separately. Runtime cost in live DCS remains unmeasured. Return the release finding to implementation and re-review.
