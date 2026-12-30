# AC-B17 — Flight law copies its state on each update

- [>] **AC-B17 — Flight law copies its state on each update.** Deferred by user decision on 2026-12-30.

`flight_law_one.update` makes a shallow copy of the law state on each step. The scheduler gates
the step to the configured law rate (30 Hz by default). The
[flight-law performance review](../../plans/flight-law-one-law/review-performance.md) carried
forward a measurement of roughly 130 µs of CPU time per second for comparable work and found
no reason to prioritize the allocation. Revisit during a relevant flight-law change or if
live stutter or jitter is reported.
