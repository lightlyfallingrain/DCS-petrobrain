# Lua formation controls

Reviewer verdict **NEEDS REVISION** at `3f5d4a5f0b7c52c9b36fec4e7f167e403f23b589`. Code under review is `de7f69cf03d257da998e0c24d436231ca5bbe10f`.

## Required finding

- The custom-follow terrain floor can rise above the cached waypoint's commanded altitude while staying within the ordinary 20 m altitude update deadband. In the Lua 5.1 hook fixture, set terrain to 465 m for x in [720, 1000) and 450 m elsewhere. Start Two following slot 3 with offsets (-300, 300, -500). Move Three from x=1000 to x=1021 after the first frame and advance another frame. The first command sets 460 m BARO. The new slot requires at least 475 m and the hook issues no update. Ensure `aircraft-layer/dcs-export/petrobrain-mission-start-hook.lua` refreshes the waypoint whenever cached altitude falls below the freshly required floor, even within the ordinary deadband. Test the terrain step with steady-enough heading and speed.

## Verification

- Independently ran the formation, radio, lifecycle and flight-control tests (146 passed), the wingman schema and hook tests (130 passed), and `luac5.1 -p` on the hook.
- Checked preset sharing, scoped recipients, mission cleanup, lead identity and cycle validation, detach through task completion, rejoin, legacy messages and paired-element behavior against E1–E5. No further required findings. Live DCS was outside this review.

Next action is implementation correction and independent re-review.
