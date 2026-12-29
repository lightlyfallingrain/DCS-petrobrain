# Collector mission recovery risk review

Performance and Security reviewed `204896839fcaf5b8c0b802a5cdaecae89fb59ee5`. **APPROVED.**

- **Performance approved.** The collector requests missing state at most once per second and stops requesting when both records match. The hook coalesces requests in its existing bounded command drain. It scans the retained roster at most once per second on demand. Known replay sequences skip mission-file resolution and retain receipt times.
- **Security approved.** The hook uses its existing loopback listener. A fixed request selects a read-only Lua chunk with no request data incorporated. Replies use the existing collector destination and validators. Duplicate and older replay cannot overwrite known roster or stop state.
- Independently passed all three recovery and replay tests, direct Lua 5.1 parsing and Git whitespace checks. The tests cover loopback retry, duplicate suppression, delayed census and throttled Lua callbacks. Live DCS pause behaviour was outside this verification.

Next action is independent Definition of Done verification.
