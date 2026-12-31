# 2026-12-31 Wingman radio and formation feedback

Requested Lua command behavior for the DCS World add-on.

## Radio channel

- Accept “set radio channel X” with an optional radio name.
- With no name, read back “<wingman number> channel X”. For a Mi-24 wingman, select R-863 by default. With an explicit name, read back “<wingman number> channel X on <radio name>”.
- Wait for readback to finish. Then look up the frequency for the chosen radio and channel through the API and pass it to `radio.set_frequency(frequency)`.
- Treat simulated radio as a transmission channel keyed by frequency. Keep aircraft-specific frequency selection rules in Lua as much as possible. Direct frequency entry is a later command for aircraft that support it.

## Formation

- On “formation F”, obtain the formation's lead-relative position table for flight members 2–4 through the API.
- Each wingman selects its own slot, applies the tight, normal or spread factor, and passes the resulting offset to `wingman.set_formation_offset(position_offset)`.

## Current behavior and open questions

- [RA-2](../../radio/ROADMAP/RA-2.md) uses one full readback for a flight call, followed by number-only replies. The current [Lua radio rules plan](../../plans/lua-wingman-radio/plan.md) resolves named presets and schedules retuning in Python. Confirm the flight readback convention and the response to an unresolved preset or omitted name where the aircraft has no default.
- [WB-B11](../../wingbrain/ROADMAP/WB-B11.md) supports relative offsets in Wingbrain guidance. Its four-ship layout has Four follow Three, and ordinary formation requests can use native steering. Confirm the intended reference aircraft and whether spoken formation should keep its whole-flight and controller behavior.
