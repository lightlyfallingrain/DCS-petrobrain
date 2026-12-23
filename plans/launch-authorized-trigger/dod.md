# DoD (self-review)

- Role: DoD, self-review (non-agentic workflow; not an independent DoD)
- Assessed revision: the commit carrying this file (tree = `1ec839f6` + pass-3 test)
- Verdict: **PASS (self-review)**. Independent DoD not done; integration needs user approval.

## Requirements

| Requirement | Evidence |
|---|---|
| U1: lamp timed per frame with the codex branch's code, event only | `sight.lua` `sample_launch_permission`; no rule, sequence file or effector added |
| U2: aircraft layer detects, pushes to body-layer | `server.py` → `JsonEventSender` → `POST /aircraft/events` → inbox wake → poll fires |
| Lit 1 s continuously, once per interval | Lua tests: hold boundary, dark frame, rewind/stop, hands-off, no connection |
| Fires `launch-authorized` promptly, once | body poll-loop test (fire once, duplicate ignored); unit tests (dedup, stale, two intervals) |
| 9K113 aircraft only | Lua call gated by `has_9k113`; body gate test (F5) |
| Trigger documented | `TRIGGER_INFO` + generated `triggers.md` (staleness test passes) |

## Checks run on this tree

- `luac5.1 -p` Export.lua + Petrobrain/*.lua: OK
- aircraft-layer pytest: 2201 passed, 12 xfailed. Touched files: ruff check/format clean, mypy clean.
- body-layer pytest: 4928 passed, 4 xfailed. Touched files: ruff check/format clean; mypy clean on touched source.
- Pre-existing, untouched: aircraft-layer `research/` ruff EXE001 + 1 unformatted; body-layer 2 unformatted files; body mypy `test_playback_tracker.py:396` (from `e29fe6798`).

## Deploy

New Export.lua + Petrobrain/ (version 2026-12-24), collector restart with `BODY_LAYER_IP` in the Windows `petrobrain.env`, body-layer restart.
