# BL-B184 — self-review (not independent)

Petrobrain is a single-player DCS World video game add-on; nothing controls real hardware.

- **Role:** self-review (non-agentic, as BL-B183). Not a substitute for independent DoD.
- **Revision:** the commit this file lands in, on `feature/rule-param-light` from `main` `b762cbf7`.
- **Verdict:** pass, two live unknowns.

## Scope

- `param.light()`: day / dusk / night from the optics' two thresholds; `nil` without a mission-clock
  reading.
- `mission-start` waits for a running mission clock (user: DCS starts paused on its briefing screen);
  fallback after `MISSION_START_CLOCK_WAIT_S` (15 s) of unpaused sim time; `mission-start-in-air`
  right after it.
- `config/rules/lights.lua`: copilot cabin flood light white at mission start, red at takeoff, when
  not day; effector `o_cabin_light`.

## Evidence

- `subproject-checks.sh body-layer --verify`: all passed (3803 fast tests).
- New tests: param values and thresholds, `nil` without source; resolver flag and previous-mission
  baseline; poll loop: paused mission waits then fires when the clock runs; no clock fires after
  sim time only (frozen sim time does not count); lights rules by day/dusk/night/unknown, seat and
  aircraft.
- Existing mission-start tests pass with the fake's clock now running (0.1 s per read).

## Checked

- The previous mission's last reading, still served after a restart, is never counted.
- Wall-clock time never ends the wait: a long briefing pause is waited out.
- Theatre unresolved: no readings, so the sim-time fallback fires it (late, never lost).

## Open (live, only by agreement)

- Whether the Hook's `mission_clock` stays identical while DCS is paused. If it moves, `mission-start`
  fires during the briefing pause, as before this change.
- `o_cabin_light` values WHITE/OFF/RED = 1/0/−1 are inferred from ED's label order.

## Found, not changed

- `mission-start-in-air` is dropped when no fresh telemetry arrives within
  `MISSION_START_RESOLVE_FALLBACK_S` (30 s wall). If Export sends nothing while paused, a briefing
  read for over 30 s on an air start loses it. Unverified; pre-existing.
