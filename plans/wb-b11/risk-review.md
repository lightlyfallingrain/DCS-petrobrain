# Performance and security review

Performance & Security · f1fd97a7200fd57cea15e184cd0a1fdb37236c1d · **APPROVED**

**Performance: approved.** The hook steers only active slots and retries releases at the existing one-second model-time cadence. The active steering loop is bounded by the numbered slots, with up to three followers and waypoint-change thresholds. Lua harness regressions confirm an expired follower receives no new steering updates while release retries, independently active steering continues, and a successful replacement cancels the pending release.

**Defensive security: approved.** The HTTP schema and Lua hook bound signed offsets to ±3,000 m, restrict leader/follower pairs, and convert formation names to fixed integer codes before interpolation. The bridge allowlist contains only validated integer flight numbers and has at most 16 entries. The existing loopback listener, per-frame datagram cap, and sequence guard apply. Guidance checks live group membership and finite geometry and clamps speed and altitude before task construction. No new listener or dependency.

Independently ran 115 focused schema and hook tests. Lua 5.1 syntax and Git whitespace checks passed. Live DCS runtime cost remains unmeasured. Advance to DoD.
