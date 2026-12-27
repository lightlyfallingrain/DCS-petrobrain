# Implementation — BL-B182

Role: Implementer. Base `bfe6f110` (plan). Verdict: ready for review.

## Changes

- `aircraft-layer/src/schema/screen_message.py`: `{"text"}` check (1..256 UTF-8 bytes, no control
  characters, no other fields).
- `collector.command_sender.WingmanSender.send_message`: `{"op": "message", "text"}` to port 7807.
- `api.server`: `POST /command/message` (400 bad body, 503 no sender, 500 send failure).
- `petrobrain-mission-start-hook.lua`: `op == "message"` → checked again →
  `trigger.action.outText(%q, 30)` via `dostring_in("scripting")`; last message per frame.
- `body-layer`: `CrewConsole.drain_briefing_ready` returns spoken flag; `body._drain_briefing_ready`
  posts `"Open briefing at <mission-interpreter-url>/"` that poll; failure logged, not retried.
- Docs: API route list, hook header, `body-layer/RUN.md`.

## Tests

- Hook Lua (`test_wingman_hook.py::TestMessage`): shown 30 s, last-of-frame, `%q` injection, bad text.
- `test_screen_message.py`: parse bounds, loopback route, 503.
- `test_briefing_link_text.py`, `test_crew_console.py`: shown once when spoken, held while line held,
  failure dropped, no MI client no text.
- `subproject-checks.sh --verify`: aircraft-layer 726 passed; body-layer 3801 passed, 4 xfailed.
  `luac5.1 -p` hook OK.

## Limits

- Not flown in DCS. Needs the deployed mission-start hook (Windows deploy copies Hooks).
- `outText` placement and look are the DCS message area.
