### Review Summary

DCS World video game add-on (Mi-24P), single-player; nothing here touches real hardware.

**Self-review**: performed by the main loop under `/non-agentic-workflow`, the same session that
wrote the fix. Done from `git diff main...HEAD` and `MI-B14.md` as written, checklist item by item,
not from memory of intent — but it is not the independent read a fresh agent gives.

Scope: `mission-interpreter/src/service/server.py` (new `POST /missions/{key}/start`),
`runs.py` (docstrings), `body-layer/src/mission_reading_client.py` (`_fetch_route` → `_post_start`),
tests in both. Matches the user's design in `mission-interpreter/ROADMAP/MI-B14.md` point by point:
key validated 400; `clear_for_rebuild` + `airborne.discard` first; stored route → 200 with
`store.load_route` then `announce_mission_start` (PUT's stored-route branch, same order); else 404
without announcing; PUT unchanged; endpoint list updated; `_get_reading` kept (used by `_run_full`).
No plan `U<n>` items (bug fix; design in the entry) — read by hand.

Checklist:
- **Player-facing / transition state**: the per-start reset (`current_key`, run-seq, airborne,
  `--rebuild`) now happens on every mission start, which is the defect fixed. Checked the
  body-layer restart-in-flight ("adopted") case: the start call now also reaches MI there. `run_id`
  no longer scopes edits (MI-10, server-side per key), so its bump is harmless; the airborne lock
  is discarded and re-set only on body-layer's next lift-off edge — see optional note.
- **Routing**: `/start` suffix overlaps no other `/missions/{key}/…` POST suffix; a nested path
  (`/missions/x/edits/start`) yields an invalid key → 400.
- **Wire floats**: no new parsing — the 200 body goes through the existing `_parse_plain_route`
  (isfinite check, nan/inf test already present).
- **Backward compatibility**: an MI without the route 404s the POST → old PUT path. Covered by the
  client's 404 test (the fake answers 404 exactly like an old MI would).
- **Tests meaningful**: the fresh-process MI test fails on the old code (no route to call);
  `test_ensure_route_sends_the_start_even_when_a_reading_is_stored` pins the exact skip that caused
  the bug. Loopback servers, no urllib mocks, per the entry.
- **Tuning constants**: none added. **Vocabulary**: untouched. **Comment pruning**: only
  docstrings extended; no durable line removed (`git diff` read).
- **Checks**: ruff format/check, mypy clean in both; `fast-tests.sh` body-layer 126 passed,
  mission-interpreter 343 passed / 3 skipped; `test_service_server.py` start/brief/rebuild subset
  14 passed after the docstring reflow.

### Required Fixes
None. (Over-long docstring lines introduced by the fix were reflowed during review.)

### Optional Refinements
- Body-layer restarted **in flight** on a mission MI holds: the start call reopens the questions
  box's Send until body-layer's next lift-off edge, which an in-air restart may never produce.
  This is what the user's design specifies (start runs PUT's `airborne.discard`), and the same
  happened before whenever the restart took the PUT path. Low consequence (the pilot could send
  areas in flight). Not filed; mention to the user.

### Verdict
APPROVED

### Review Confidence
Full read of the source and test diff — self-review (see summary).
