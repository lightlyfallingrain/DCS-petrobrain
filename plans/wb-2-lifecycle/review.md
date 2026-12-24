# WB-2 self-review (non-agentic workflow)

Role: self-review (Reviewer + Performance & Security), not independent. Revision: `e31323a7`.

**Verdict: PASS (self-review).** Independent DoD has not run.

## Checks run on `e31323a7`

- aircraft-layer: `subproject-checks.sh --verify` passed; full suite 2220 passed, 12 xfailed.
- body-layer: `subproject-checks.sh --verify` passed; full suite 4946 passed, 4 xfailed.
- `luac5.1 -p` on the hook and on the extracted `CENSUS_CODE` chunk; the chunk also runs under
  luajit against stubbed DCS objects (`test_flight_roster.py`).
- `tools/generate_defaults.py --write`: three `wingbrain.*` keys added, nothing else changed.

## Accepted decisions → evidence

| Decision | Evidence |
|---|---|
| U1 in-process, one object per wingman, own 1 Hz staggered tick, isolation | `wingbrain/manager.py`, `wingbrain.py`; `test_ticks_are_staggered` |
| U2 `body-layer/src/wingbrain/` | package location |
| U3 stop event on the mission-start hook; restart and link loss also stop | hook `onSimulationStop`; `test_stop_event_stops_all`, `test_restart_…`, `test_link_loss_stops_after_bound` |
| U4 AI only; other type kept | `test_human_member_skipped_other_type_kept` |
| Flight of one starts nothing | `test_flight_of_one_starts_nothing`, `TestCensusChunk` |

## Findings

- Fixed during review: test fake without `get_flight_roster_latest` logged a traceback every poll
  and slowed timing-sensitive tests (2 failures under `-n 8`); fake given the method.
- Accepted: roster is one loopback UDP datagram per mission, like the mission-start event itself.
- Accepted, existing limitation: the hook's sequence restarts at 1 with DCS, which body-layer's
  mission-start check already cannot tell from the same mission.
- Performance: with a wingbrain running, two more GETs per poll (world objects, unit velocity) and
  an O(objects) join per wingbrain. Nothing extra for a flight of one. The hook makes one bridge
  call per mission, plus one each second while it waits for the player.
- Security: new read-only LAN `GET`; the loopback receiver is shape-validated; the census code is a
  fixed literal with no runtime splice. No new risk class.
- Knowledge boundary: a wingbrain reads its own wingman's DCS state (its own aircraft), never
  Petrovich's belief, and nothing flows from it into Petrovich's belief.

## Not verified

- Live DCS: census, stop and wingbrain start/stop in a real flight. No live check was agreed.
  Deploying needs the hook copied and DCS restarted (`aircraft-layer/WORKFLOW.md`).
