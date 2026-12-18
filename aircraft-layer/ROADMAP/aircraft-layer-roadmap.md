# Aircraft Layer — Roadmap

## Open / in progress

- [[AC-B3]] — Split the export throttle
- [[AC-B4]] — Measure `LoGetWorldObjects` FPS cost live
- [[AC-B6]] — Report when audio playback has actually stopped
- [[AC-B10]] — A dead Hook and an empty scene are indistinguishable downstream
- [[AC-B11]] — Unbounded `Content-Length` read on every `TelemetryAPIServer` POST handler
- [[AC-B14]] — `handle_ai_pilot_goal_command` skips the Lua-side enum/bound check its siblings have
- [[AC-B17]] — `law_update` copies the whole ~25-key law state with `pairs()` every active frame
- [[AC-B18]] — Per-frame `GetDevice(0)` lookups keep growing across `Export.lua` modules (18+ now)
- [[AC-B20]] — `arm_lease_s` 10 s ceiling is declared in three places with no parity test
- [[AC-B21]] — `_FLIGHT_CONTROL_LIMITS_BOUNDS` silently drops unknown `limits` keys
- [[AC-B24]] — A non-finite collective rate passes `law_clamp` into `u_c`

## Deferred

None.

## Closed IDs

[[AC-1]], [[AC-2]], [[AC-3]], [[AC-4]], [[AC-5]], [[AC-6]], [[AC-7]], [[AC-8]], [[AC-B1]], [[AC-B2]], [[AC-B5]], [[AC-B7]]
[[AC-B8]], [[AC-B9]], [[AC-B12]], [[AC-B13]], [[AC-B15]], [[AC-B16]], [[AC-B19]], [[AC-B22]], [[AC-B23]]
