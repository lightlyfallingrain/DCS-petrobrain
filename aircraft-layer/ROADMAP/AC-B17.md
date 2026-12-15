# AC-B17 — `law_update` copies the whole ~25-key law state with `pairs()` every active frame

- [ ] **`law_update` copies the whole ~25-key law state with `pairs()` every active frame.** #status/open Filed 2026-11-18 at the BL-16 mode 1 M1+M2 merge. Perf MONITOR from `plans/flight-control/perf-m1-m2.md` (BL-16 mode 1 M1+M2): one table allocation per active frame in `flight_control.lua`. No measured symptom; fix when next touched with an explicit field-by-field return (`law_init_at_take`'s style). Escalate only on a live stutter/jitter report.

**2026-12-15, BL-B154 Stage 8:** `law_update` itself is deleted. The subject moves, not closes:
`flight_law_one.lua`'s `M.update` (the one law's own per-step function) does the same shallow
`copy(state)` of the whole state table, at the same gated ~`law_hz` (≈30 Hz) rate, not every DCS
frame. Performance review (`plans/flight-law-one-law/review-performance.md`) measured this
independently and found it the same shape and call rate already accepted as negligible for the law
it replaces (~130 µs/s of CPU against a multi-millisecond frame budget) — MONITOR stands, no
escalation; fix when next touched, same as before.
