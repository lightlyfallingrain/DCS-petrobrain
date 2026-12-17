### Debug Report — MI-B14

DCS World video game add-on (Mi-24P), single-player; nothing here touches real hardware.

Performed by the main loop under `/non-agentic-workflow` (no subagent).

### Observed Issue
The pilot brief page (`GET /brief/current`) answered 404 "no mission has started yet" while
body-layer had the route and had said "Briefing ready.", whenever MI already held a stored reading
for the mission and the MI process had been restarted since it last saw that mission.

### Hypothesis
`RunManager.announce_mission_start` — the only setter of `_current_key`, which `/brief/current`
reads — ran only inside `PUT /missions/{key}`. body-layer's `_fetch_route` first did
`GET /readings/{key}` and skipped the `PUT` when the stored reading carried `route` and
`start_kind`. So a mission MI already knew never announced its start. The skipped `PUT` also
skipped `clear_for_rebuild` (`--rebuild` never fired) and `airborne.discard` (BL-B12 lock could stay
set across a restart of the same mission), and the run-seq bump MI-10's edits rely on.

### Evidence
Code read on `main` @ `402575f2`: `server.py` `_handle_put_mission` is the sole caller of
`announce_mission_start`; `mission_reading_client.py` `_fetch_route` GET-first short-circuit.
Regression test `test_start_on_a_stored_mission_in_a_fresh_process_sets_the_current_mission`
reproduces it: a second server process on the same store answers `/brief/current` 404 until a
mission-start call arrives — on the old code there was no such call body-layer would make.

### Fix Applied
The user's design (`mission-interpreter/ROADMAP/MI-B14.md`, 2026-12-17):
- **MI** `POST /missions/{key}/start`, no body: key validated (400); runs PUT's opening steps
  (`clear_for_rebuild`, `airborne.discard`); stored route → 200 with `store.load_route(key)` and
  `announce_mission_start`, exactly PUT's stored-route branch; else 404 with nothing announced.
  `PUT` unchanged. Module docstring route list and two `runs.py` docstrings updated.
- **body-layer** `_fetch_route` replaces the `GET /readings/{key}` pre-check with `_post_start`:
  200 → its `route`/`start_kind`; 404 → the existing `.miz` fetch + `PUT`. `_get_reading` stays —
  `_run_full` polls with it.
- Backward compatible: an MI without the route answers 404 to the POST, which takes the old `PUT`
  path.

### Verification
New MI tests (loopback server): unknown key → 404 and current key unset; malformed key → 400;
fresh process on stored key → 200 equal to PUT's body, `/brief/current` resolves; start bumps
`current_run_seq` like a PUT; start clears airborne; `--rebuild` → cleared, 404, the following PUT
re-reads (`cold`) and announces. body-layer client tests: stored → start only, no `.miz`/PUT;
stored reading present → start still sent; unknown → start 404 then fetch + PUT.
Checks: ruff format/check and mypy clean in both subprojects; `test_service_server.py` 61 passed,
`test_mission_reading_client.py` 13 passed; `fast-tests.sh` body-layer 126 passed,
mission-interpreter 343 passed / 3 skipped.
