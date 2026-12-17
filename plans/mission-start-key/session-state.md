# MI-B14 (mission-start-key) — session state / resume point

**Transient working file. Deleted at DoD.** Mode: non-agentic (`/non-agentic-workflow resume mission-start-key`)

DCS World video game add-on (Mi-24P), single-player; nothing here touches real hardware.

Branch: `fix/mission-start-key` · worktree `/Users/sg/Code/DCS-petrobrain-mission-start-key` · base `main` at `402575f2`

Sequence: bug fix — Debugger → Reviewer → DoD. **Perf and security skipped by user direction**
(2026-12-17, *"skip perf and sec"*, recorded in `mission-interpreter/ROADMAP/MI-B14.md`), so
segment 3 is skipped.

| Segment | State | Outputs |
|---|---|---|
| 1 Investigation | done | cause confirmed in code; design is the user's, in `mission-interpreter/ROADMAP/MI-B14.md` |
| 2 Debug (fix) + review | done — review APPROVED (self-review) | `plans/mission-start-key/debug.md`, `review.md` |
| 3 Perf + security | skipped (user) | — |
| 4 DoD + merge | not started | `dod-check.md` |

## Next action
Segment 4: perform DoD (`.claude/agents/dod.md`) — `fast-tests.sh --full` for body-layer and
mission-interpreter, `dod-check.md`, MI-B14 entry to done (with the "next milestone" line), desk-check
card (`#needs-flight` from the entry), delete this file in the DoD commit, then `/merge`.

## User decisions this session
- 2026-12-17: lightweight (non-agentic) workflow for MI-B14.
- 2026-12-17: segment 2 approved ("go ahead").

## Open questions for the user
None.

## Things a resuming session would otherwise get wrong
- Cause re-confirmed on `402575f2`: `server.py` `_handle_put_mission` is the only caller of
  `announce_mission_start`; `mission_reading_client.py` `_fetch_route` GETs `/readings/{key}` first
  and skips the PUT when `route`+`start_kind` are present.
- `_get_reading` must **stay**: `_run_full` polls with it.
- Backward compatible for free: an old MI without `POST /missions/{key}/start` answers 404
  `not found: <path>`, which the client treats as "unknown key" → `.miz` fetch + PUT, the old path.
- PUT's stored-route branch returns `store.load_route(key)` as-is; start's 200 must return the same
  thing, so a stored route missing `start_kind` fails the same way it would via PUT.
- `clear_for_rebuild` is idempotent per process (`_rebuilt` set): calling it in start and again in
  the following PUT is harmless.
