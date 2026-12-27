# Briefing link as DCS text (BL-B182)

DCS World video game add-on. Roadmap: `body-layer/ROADMAP/BL-B182.md`. Base `ec16b6fe`.

## Scope

- In: one DCS on-screen text "Open briefing at <url>/" when "Briefing ready." is spoken.
- Out: other lines, a general message feature for other callers, briefing-page changes.

## Design

```
CrewConsole.drain_briefing_ready -> True (line spoken)
  body.py -> AircraftClient.post_screen_message(text)     HTTP POST /command/message {"text"}
    aircraft-layer api -> schema.screen_message (checks)  UDP 127.0.0.1:7807 {"op":"message","text"}
      petrobrain-mission-start-hook.lua (checks again)    net.dostring_in("scripting",
                                                          trigger.action.outText(%q, 30))
```

- Reuses the mission-start hook's existing wingman listener and `WingmanSender` socket; no new
  port, process or dependency.
- Text: string, 1..256 UTF-8 bytes, no control characters; checked in collector and hook,
  spliced into the bridged chunk only through `%q` (the `attack` target's pattern).
- Hook applies at most one message per frame; the listener exists only while a mission runs,
  so a message between missions is dropped.
- Display time 30 s, a fixed hook constant (display only, no behaviour).
- Body-layer: a failed post is logged once and dropped (display-equivalent output, never stops
  the poll loop).

## Verification

- aircraft-layer: schema tests, API route test, hook Lua test (stubbed `dostring_in`).
- body-layer: drain returns spoken flag; body posts the text exactly once with the URL.
- Full suites of both subprojects at DoD.
