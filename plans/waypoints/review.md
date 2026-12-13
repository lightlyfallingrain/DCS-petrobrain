# Waypoints Stages 1–2: review

DCS World video game add-on. Reviewed by the main loop at the user's request (2026-12-13: *"A, but
do it yourself."*), against `plans/waypoints/plan.md` (amendments 1–3), diff `main...29b49f9c`.

**Verdict: APPROVED after two fixes (applied in the review commit).**

## Plan coverage

| plan item | where | status |
|---|---|---|
| `WaypointList`, record, batch parser | `body-layer/src/belief/waypoints.py` | met |
| LAN listener, DELETE/POST, caps, 400 leaves list unchanged | `body-layer/src/waypoint_api.py` | met |
| clear at mission start, before the route fetch | `_maybe_start_mission_briefing` → `_clear_waypoints_for_mission_start` | met (both call sites, with or without an MI client) |
| `.miz` route once per mission start, never over a Send | `_load_route_waypoints` from `_advance_mission_briefing` | met |
| ground heights via the mark relay, generation-checked | `PendingWaypointHeight`, `_pending_mark_heights_to_send`, `_apply_mark_elevations` | met |
| listener object survives the runner's reset | `reset_for_new_mission` passes `waypoints`; `_RUNNER_PRESERVE` updated | met |
| nothing said on a set (Q2) | no speech in any path | met |
| MI: rows carry position, sender, `send-waypoints`, `--body-layer-url`, run script | `nav_edit.py`, `waypoint_sender.py`, `server.py`, `__main__.py` | met |
| unresolved row refuses the whole Send | `rows_to_wire` → 400, nothing sent (tested) | met |
| no IP literal in tracked files | run scripts use `$BODY_LAYER_IP` / `0.0.0.0` | met |

## Findings

1. **Fixed — the run docs did not mention the new flags or route.** `body-layer/RUN.md` gains
   `--waypoint-api-host`/`--waypoint-api-port`; `mission-interpreter/RUN.md` gains
   `send-waypoints` and `BODY_LAYER_IP`.
2. **Fixed — a Send racing a mission start could block that mission's `.miz` route.** The listener
   callback set `waypoints_set_this_mission` after the poll thread's mission-start clear had already
   run, so the new mission's route never loaded and the list stayed empty. The callback now acts
   only if its generation is still the list's own; test
   `test_send_superseded_by_mission_start_does_not_block_the_route`.
3. **Accepted — a Send whose POST fails after the DELETE leaves Petrovich with no waypoints** until
   the pilot sends again. This is the delete-then-set the user specified; the page gets a 502.
4. **Accepted — Send works only once the mission has a full reading** (MI needs the theatre). The
   brief page itself exists only then, so the button can never be pressed earlier.
5. **Carried to Stage 3 — waypoint heights arrive only while the terrain relay runs**, which needs the
   aircraft layer's start-up reset confirmed (same as marks). "Scan waypoint N" must refuse with
   "height not known yet" until then, as `scan_mark` does.

## Constants

`DEFAULT_PORT = 7805`, `MAX_BODY_BYTES`, `MAX_WAYPOINTS`, `MAX_TEXT_LEN`, `SEND_TIMEOUT_S` are protocol
or bookkeeping values, not behaviour: plain literals, correctly outside `tuning.py`.

# Stage 3 and amendment 4: review

Reviewed by the main loop at the user's request (2026-12-13: *"do review of stage 3. Not perf or
security."*), diff `7be2f5b8..02931931` against `plans/waypoints/plan.md` Stage 3 and amendment 4.

**Verdict: APPROVED after one fix (rules README, applied in the review commit).**

| plan item | where | status |
|---|---|---|
| read-only `waypoint.get/count/fly_to`, no write action | `rules/actions.py` `WAYPOINT_ACTIONS`, `engine.py` prelude, `_waypoint_ops_fn` | met; test asserts the action set |
| 0-based everywhere | action bounds `lo=0`, Lua guards `>= 0`, `mark.from_waypoint` `lo=0` | met |
| speech hears "waypoint zero" | audio-adapter test: "zero", "oh", "0" → 0 | met |
| scan looks at ground height only, refused until known | `waypoints.lua` `scan_waypoint` uses `altitude` (= `ground_y`) | met |
| set mark from waypoint N | `_mark_offset_from` shared with `from_mark` | met; offset checked against `offset_from_mark` |
| fly to waypoint: heading only, no auto-advance, holds its point (E9) | `fly_to_mark(kind="waypoint")`, goal keeps `world_center` | met; arrival "Over waypoint N." |
| "no waypoints yet" retired | `NO_SUCH_WAYPOINT` | met |
| Send button sends the plan as shown | `onNavSend`, edited or fresh state; typed text commits on blur before the click | met (JS syntax-checked only) |
| ack once, intercom open, after the set only | `drain_waypoints_received` via `_drain_briefing_line`; set-only, generation-checked | met |

## Findings

1. **Fixed — `config/rules/README.md` still documented `mark.from_waypoint` as the D10 stub and had
   no `waypoint.*` rows.** Updated: the 3-argument `mark.from_waypoint`, `waypoint.get/count/fly_to`,
   and the ground-height vs planned-altitude distinction.
2. **Accepted — the Send button is untested in a browser** (no JS harness in this project).
   `#needs-flight` covers it.
3. **Carried — waypoint heights need the aircraft layer's reset confirmed** before "scan waypoint N"
   works (Stage 1–2 review finding 5). "Height not known yet" is the answer until then.
4. **At merge — command map redraw** (the map shows `main` only).
