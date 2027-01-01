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

## Confirmed decisions

- **U1 Answered.** Keep [RA-2](../../radio/ROADMAP/RA-2.md) flight readbacks. The first responding wingman gives the full readback, followed by number-only replies.
- **U2 Answered.** When no preset is available, including an omitted radio on an aircraft without a default, say “petrobrain error - no radio channel data” and leave the frequency unchanged.
- **U3 Answered.** Two and Three use One as their reference. Four uses Three, consistent with [WB-B11](../../wingbrain/ROADMAP/WB-B11.md).
- **U4 Answered.** The Mode 1 formation command must be addressed to “Flight”. Each wingman who receives it on the current frequency applies its own slot. A wingman tuned elsewhere keeps its assignment.
