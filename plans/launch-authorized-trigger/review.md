# Review (self-review)

- Role: Reviewer, self-review (non-agentic workflow; not an independent review)
- Assessed revision: U2 rework (aircraft layer detects and pushes) on `6e65f409`, committed together with this file
- Verdict: **PASS (self-review)**. Independent review/DoD not done.

## Pass 1 findings

| ID | Outcome |
|---|---|
| F1 skew window on the servo sample | Obsolete: body no longer reads the servo line. |
| F2 1–2 s lit intervals missed at 1 Hz | Resolved by U2: Lua checks every frame, so every interval ≥ 1 s sends one event. |
| F3 comment placement in `sight.lua` | Fixed: the lamp block now sits above `sight_servo_tick`'s comment. |
| F4 mypy errors in the new tests | Obsolete: the tests were rewritten; mypy reports no errors in touched files. |

## Pass 2 notes (no blocking finding)

- A lost POST loses that interval's trigger (plan: no fallback). Collector logs once per outage.
- `_LAUNCH_EVENT_MAX_SKEW_S` (5 s) is a validity guard, not tuning, so it is a plain `Final`.
- `AudioEventInbox`/`audio_events_api.py` now also carry cockpit events; names kept, docstrings updated.
- Security: one new LAN route on the existing listener, the same body-size cap, strict validation (exact keys, finite numbers, `lit_since <= t`). LAN peers are out of the threat model.
- Deploy needs the new Export.lua, a collector restart with `BODY_LAYER_IP` in the Windows `petrobrain.env`, and a body-layer restart.

## Checks run on the committed revision's tree

- `luac5.1 -p` Export.lua + Petrobrain/*.lua: OK
- aircraft-layer pytest: 2201 passed, 12 xfailed. ruff check/format clean. mypy: no errors in touched files.
- body-layer pytest: 4927 passed, 4 xfailed. ruff check/format clean (after an import-order fix in a test). mypy: no errors in touched files.
