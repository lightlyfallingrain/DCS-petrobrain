# BL-W19 — implementation

Role: Implementer (self-review, non-agentic workflow). Revision `7dba372f`.

## U-ID coverage

| ID | Where |
|---|---|
| U1, U2 | `rules/actions.py` `PARAMS["mission_phase"]`/`["waypoint_reached"]`; `ActionContext.mission_phase`/`waypoint_reached` closures (`body.py` `main`) |
| U3 | `belief/mission_phase.py` `scan_reached`, used by `MissionPhaseTracker.update` and `HeldWaypointReachedTracker.update` |
| U4 | `value_arrived_edge`; `body.py` `_fire_route_progress_triggers`, runner `trigger_seen_*` fields reset with the mission |
| U5 | `EffectorTrigger.WAYPOINT_REACHED` |
| U6 | `HeldWaypointReachedTracker`: index + `departed` reset on a new `WaypointList` generation; gate = current list's lowest index |
| F4 / P1 | `MissionPhaseTracker.rebuilt`: carries progress only when route geometry and gate are unchanged; route-only tracker gated on its lowest route index |
| F7 | `tuning.real("belief.mission_phase.WAYPOINT_CAPTURE_RADIUS_M", 3000.0, 500..10000, uncalibrated)`; `config/defaults.toml` regenerated |
| Docs | `config/rules/README.md` param rows; `config/sequences/triggers.md` regenerated |

## Deviations from plan

- `HeldWaypointReachedTracker` and `value_arrived_edge` live in `belief/mission_phase.py` (beside `scan_reached`), not `body.py`. `Waypoint` is a type-only import there (`belief.waypoints` imports `mission_phase`).
- Rebuild extracted to `_rebuild_mission_phase_tracker` so the P1 sequence is tested against the real code path.
- `check_rules.py` needed no change: bare context reads `nil` for both params.

## Tests

- `tests/test_route_progress.py` (13): gated scan, same-base departure→return, P1 route-only→full on the ramp reads `"departure"`, F4 carry-over, new route starts fresh, held-list WP0 vs coincident last point, Send reset, edges, trigger fire-once/no fire on reset, params.
- Not unit-tested: the `mission_start_resolving` hold-back in the poll loop (inline; reviewed by reading).

## Checks run at `7dba372f`

- ruff format/check, mypy (117 files): clean.
- Full body-layer suite: 4842 passed, 4 xfailed.
- `tools/check_rules.py`: ok, 11 rule files.
