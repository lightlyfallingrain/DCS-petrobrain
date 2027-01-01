# Aircraft Layer — Roadmap

## Open / in progress

- [[AC-B10]] — A dead Hook and an empty scene are indistinguishable downstream
- [[AC-B11]] — Unbounded `Content-Length` read on every `TelemetryAPIServer` POST handler
- [[AC-B18]] — Per-frame `GetDevice(0)` lookups keep growing across `Export.lua` modules (18+ now)
- [[AC-B20]] — `arm_lease_s` 10 s ceiling is declared in three places with no parity test
- [[AC-B21]] — `_FLIGHT_CONTROL_LIMITS_BOUNDS` silently drops unknown `limits` keys
- [[AC-B24]] — A non-finite collective rate passes `law_clamp` into `u_c`

## Deferred

- [[AC-B4]] — Measure `LoGetWorldObjects` FPS cost live (split the export throttle if it costs)
- [>] [AC-B17](AC-B17.md) — Flight law copies its state on each update

## Closed IDs

[[AC-1]], [[AC-2]], [[AC-3]], [[AC-4]], [[AC-5]], [[AC-6]], [[AC-7]], [[AC-8]], [[AC-B1]], [[AC-B2]], [[AC-B5]], [[AC-B6]], [[AC-B7]]
[[AC-B8]], [[AC-B9]], [[AC-B12]], [[AC-B13]], [[AC-B15]], [[AC-B16]], [[AC-B19]], [[AC-B22]], [[AC-B23]], [[AC-B14]], [[AC-B3]]

- [x] [AC-9](AC-9.md) — DCS's VOIP keys as the ICS and radio triggers
- [x] [AC-B25](AC-B25.md) — Export attributed DCS firing events
