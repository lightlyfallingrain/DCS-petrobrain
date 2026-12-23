# BL-W19 — review

Role: Reviewer + Performance & Security (**self-review**, non-agentic workflow; not an independent DoD). Assessed `7dba372f`.

**Verdict: APPROVED (self-review).**

## Correctness

- Restart: runner reset gives a fresh held tracker and `trigger_seen_*` = `None`; `waypoints.clear()` bumps the generation. Triggers are held while the start resolves, so the first phase / WP0 fire after `mission-start`.
- Send: the generation changes, so the index and gate reset. A new non-`nil` value fires again. A list never reached reads `nil` and does not fire.
- Param closures are lambdas over `crew_runner`, never a bound method of the tracker. Reset re-runs `__init__` and replaces the tracker object.
- Threads: the poll thread writes scalar fields; the rule thread reads them. `WaypointList.snapshot()` is locked. Same pattern as `theatre`.
- Air start: phase stays `nil` (P2). The held list still counts.

## Residual risks (accepted)

- A Sent list whose WP0 is not the base, while its last point is, still jumps to the last index on the ramp (alignment residual).
- Carry-over compares route coordinates exactly. Both MI readings take the raw `.miz` floats (`runtime/route_read.py`, `runtime/compile.py`), and JSON keeps them exact. A mismatch would only rebuild fresh. Airborne between waypoints, that would mean phase `nil` until the next waypoint.

## Performance / security

- Per poll it scans a few dozen points twice. No I/O, no new network or file surface, no new input parsing.
