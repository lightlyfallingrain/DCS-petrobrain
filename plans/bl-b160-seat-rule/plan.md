# BL-B160 — Seat change while Petrovich flies

Video game add-on context: Petrobrain is a hobby add-on for the DCS World flight-simulation video game;
Petrovich is a simulated crew member, nothing here touches real hardware.

Workflow: non-agentic (user, 2026-12-22). Verdicts here are self-review.

## Goal

A seat change while Petrovich flies (mode 1 or 2) does not move the controls under him.

## Diagnosis (card 12 r3 trace, `docs/acceptance/logs-2026-12-14/b154-card12-r3/trace.jsonl`)

```
t=2637.99 swap front→pilot   DCS cross-fades the arg sets over ~1.5 s:
                             pilot 1100-1103: 0.42 → 0.01 → back up
                             operator 1110-1113: 0 → 0.42 → 0
                             pilot+operator ≈ written command (mean |err| 0.015)
law reads fc_capture_seat only (fixed at take) → measured stick ≈ 0
law base = measured + delta  → drives stick/lever/pedal toward 0: the "jerk"
t≈2641 swap back to front    operator set now live, pilot set 0 to the end;
                             law keeps reading 0 → stick forward → nose −21° → water
```

- The jerk is the law reacting to a wrong measurement. Stops/damper are not the cause (pedal never at a
  stop ceiling); the damper rule stays as the user's rule, credited with no fix.
- The same fixed-seat read feeds the pedal write-bias and pedal-ceiling learners.

## Decisions

- **U1 Answered (2026-12-22):** "if Petrovich is flying when player switches seat, do not switch pedal
  damper". Done: `body-layer/config/rules/switches.lua`, commit `8cd1be61`.
- **U2 Answered (2026-12-22):** fix the read in BL-B160, "Follow the live seat".

## Design (aircraft-layer `flight_control.lua`)

| Frame state (both sets, `LIVE_SEAT_ZERO_EPS`) | Measured control while active | Learners |
|---|---|---|
| exactly one set live | that set | learn |
| both live (cross-fade) | last written command minus write bias (what the axis holds) | paused |
| neither live | capture seat (all near 0 either way) | learn |

- `update_live_seat_tracking` records this frame's state; one read helper serves `read_measured`,
  `learn_write_bias` and the pedal-ceiling gate.
- Take capture (`resolve_capture_values`, unpark capture) unchanged.
- Not active: unchanged (last steady seat).
- Flag-gated debug line when the read source changes while active.

## Verification

- Lua tests: swap during active → measured follows the new live set; fade frames → measured = last
  command; learners do not move during a fade.
- `.claude/scripts/subproject-checks.sh aircraft-layer --verify`, full aircraft-layer suite, body-layer
  rule tests, `luac5.1 -p`.
- Live check only if the user asks: mode-1 hover, swap seats twice.
