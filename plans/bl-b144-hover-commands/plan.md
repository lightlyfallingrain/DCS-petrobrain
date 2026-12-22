# BL-B144 — Mode 1 hover commands

Video game add-on context: Petrobrain is a hobby add-on for the DCS World flight-simulation video game;
Petrovich is a simulated crew member, nothing here touches real hardware.

Workflow: non-agentic (user, 2026-12-22). Verdicts here are self-review. Base: `experiment/codex` `489b0f9e`.

## Goal

In mode 1 at hover, Petrovich takes "move left/right/forward/back", "move up/down" and "hold", written as
Lua rules (X-T33), so the player can unmask, slide and hold a spot without touching the controls.
Spec, expectations E1–E13 and answers: `body-layer/ROADMAP/BL-B144.md`,
`plans/flight-lift-vector/alignment.md` ("Goal check — 2026-11-29", "Answers — 2026-12-16").

## Behaviour (accepted answers)

| Word (mode 1) | Accepted when | Does | Ends when |
|---|---|---|---|
| move left/right/forward/back | ground speed < 25 km/h | slides at 10 km/h over the ground, nose-relative; heading, height held | "hold", another direction, "speed …" (any value), park/unpark, "I have controls" |
| move up | ground speed < 25 km/h, pedal not pinned at its margin | climbs 2 m/s, slower as pedal runs out; genuinely unable for a moment says "Unable, no right pedal." once, keeps the move, climbs again once pedal frees | "hold", "altitude …"/"climb …", "speed …" over 25 km/h, park/unpark |
| move down | ground speed < 25 km/h | sinks 2 m/s; above 15 m stops within half a metre of it, on arrival, not early; eases toward bare ground if never stopped, never below 0. At or below 15 m, or once committed, goes on down (U1) | "hold", the 15 m stop, "altitude …", "speed …" over 25 km/h, park/unpark |
| hold | anything moving, or < 25 km/h | comes to rest gently, then keeps that spot (~8 m), heading and height; error worked back slowly | a new goal |
| any of these above 25 km/h, nothing moving | — | "Unable, not in hover." | — |

A move up/down that ends without a height goal of its own (any "Ends when" cell above bar "altitude …"/"climb …") comes back to the player's own barometric reference, at the height reached, if he had one and it clears the 50 m floor; AGL otherwise (`flight_law_one.hover_v_end_ref`).

- "heading …"/"turn …" and "altitude …" run alongside a slide (Q5). A heading change at hover is a pedal turn (exists).
- Park or unpark during a move: the move ends, he holds the hover, "Holding." (Q6).
- "Speed 0" unchanged: zero ground speed, drift accepted (Q3).
- Mode 2 unchanged (ED's translate and 2 m step).

## Design

```mermaid
flowchart LR
  W["'move left'"] --> R["flight.lua rule<br/>(mode 1 branch)"]
  R -- "param.flight_mode() / param.ground_speed_kmh()" --> C{"< HOVER_MAX_KMH?"}
  C -- no --> U["Unable, not in hover."]
  C -- yes --> A["flight.hover_move('left', MOVE_KMH)"]
  A --> WIRE["POST /command/flight<br/>kind=set, hover part"]
  WIRE --> FD["flight_desired.lua<br/>desired.hover + stamp"]
  FD --> LAW["flight_law_one.lua<br/>hover goal rows"]
  LAW --> ST["status: fd_hover_*,<br/>ground speed, end cause"]
  ST --> TRG["trigger 'hover-stop'<br/>(cause floor / mode)"]
  TRG --> R2["flight.lua trigger rule:<br/>'Holding, fifteen metres.'"]
```

Who owns what (code owns truth, rules own words and the user's numbers):

| Layer | Owns |
|---|---|
| `config/rules/flight.lua` | mode branch, hover test (`HOVER_MAX_KMH` 25), rates (`MOVE_KMH` 10, `VMOVE_MPS` 2), `MOVE_DOWN_STOP_M` 15, every readback and unable line, the stop line |
| body-layer | `param.ground_speed_kmh()` (status `fc_est_v_g`), `flight.hover_move/hover_vertical/hover_hold` mode-1 actions (one `set` request each), trigger `hover-stop` from the status' end cause, mode-2 actions unchanged |
| aircraft-layer `flight_desired.lua` | `desired.hover` part on the one numbered channel: `move` (dir, kmh), `vmove` (dir, mps, stop_m or none), `hold`; same-channel rules below; end cause on the status line |
| aircraft-layer `flight_law_one.lua` | the goals themselves, every frame: nose-frame ground-velocity goal, moving height reference, the stop at `stop_m`, spot hold |

Channel rules (`flight_desired.apply_set`):

```
speed …          → ends move                    (same channel: ground velocity)
altitude/climb … → ends vmove                   (same channel: height)
heading/turn …   → no effect on move/vmove      (Q5)
hover move       → replaces move; keeps vmove
hover vmove      → replaces vmove; keeps move
hover hold       → ends move + vmove, spot = where he comes to rest
take/release/park/unpark → clears hover part; end cause "mode" if a move ran
```

Law rows (at hover, λ ≈ 0; no new law, goal inputs only):

```
forward/back: speed goal along the nose, signed (back = negative; today bounded at 0, widened
              only for a hover move, |v| ≤ MOVE_KMH)
left/right:   drift hold goal v_g_r* = ±MOVE_KMH (bank stays within drift_bank_max_deg)
vmove:        height reference moves at ±VMOVE_MPS; the pedal line (`line_ped`) already caps
              collective by right pedal left, so the climb slows or stops by itself; VRS and sink
              bounds unchanged. Reaching stop_m: reference stops there,
              vmove cleared, end cause "floor"
hold:         spot = position when ground speed first < rest band after "hold"; velocity goal =
              −k·error, capped (~1 m/s), deadband ~2 m; heading/height as held
```

## Decisions Requiring User Input

- **U1 Answered (2026-12-22): "Only hold".** A "move down" said at or below 15 m goes on down until
  "hold"; the existing sink/VRS bounds still apply. No hard low stop.
- **U2 Answered (2026-12-22):** "move back" slides backwards at 10 km/h on the nose.
- **U3 Answered (2026-12-22):** design accepted, "Build it".

## Stages

1. aircraft-layer: `desired.hover`, channel rules, law goal rows, status fields; toy-plant tests
   (slide speed, stop at `stop_m`, spot held within 8 m, pedal-limited climb, channel interactions).
2. body-layer: actions, `param.ground_speed_kmh`, `hover-stop` trigger, wire schema both sides.
3. rules: mode-1 branches and stop line in `flight.lua`; `tools/check_rules.py`; command map unchanged
   (no new words).
4. Self-review, full suites of both subprojects. Live card only if the user asks.

## Risks

- Backward speed goal widens a bound every source of speed shares: only the hover part may go below 0.
- Spot hold vs drift hold fighting: spot hold feeds the drift goal, never a second sideways loop.
- Look-ahead terrain grid points along the nose; a sideways or backward slide at 2.8 m/s relies on the
  height hold over the ground beneath (alignment, "Look-ahead direction").

## Self-review (2026-12-22)

Revision: `feature/bl-b144-hover-commands` after `fcae05b1`, plus the Stage 4 fixes.

| Finding | Fix |
|---|---|
| A move up/down never updated `desired.alt_m`: after "hold" or a park, status, "climb …" and the park carry used the old height | the height plan is written back to `desired` every step while a move runs, and at the law's own end; stamps taken as applied (`test_a_move_up_or_down_carries_its_height_plan_into_the_desired_state`) |
| A slide without `hover_kmh`, or up/down without `hover_mps`, was accepted and flew nothing | refused `bounds` in `validate_flight_fields` |

Checked: no new Lua globals (bytecode diff, three law/channel files); closed vocabularies and bounds
on the API, in Lua and on the rule actions; the per-step write-back is one table write.

Checks: aircraft-layer `--verify` and full suite; body-layer `--verify` and full suite;
`tools/check_rules.py`. Command map unchanged (no new words).

## BL-B180 — Gaps closed

`body-layer/ROADMAP/BL-B180.md` filed six gaps after this feature merged;
the resulting behaviour:

By gap: (1) stop ends only on arrival within `hover_down_arrival_tol_m` (0.3 m); a repeat "move
down" bypasses it once committed or within `hover_down_bypass_margin_m` (2 m). (2) speed above
`lambda_hover_kmh` (25 km/h) also ends a move up/down. (3) below. (4) `M.hover_v_end_ref` reverts
every end without its own height goal to the player's own barometric reference, at the height
reached. (5) `hover-stop` says "Fifteen metres." while a slide still goes, not "Holding". (6) an
unstopped sink eases toward bare ground, `alt_goal_m` never under 0.

**Gap 3 reworked.** The pedal binding a move's rate to 0 is not "cannot climb" — any sustained
pedal-limited climb saturates `up_rate`, climbing or not. Two readings now, neither ending a
move: `ped_margin_blocked` (pedal pinned at its margin for a moment while not climbing) backs the synchronous refusal of "move up"; a running move genuinely not climbing
(`lim_reason == "ped"`, vertical speed at or under 0.1 m/s for 3 s) counts `ped_notice_n` up once
per accepted move, through trigger `hover-ped-notice` — never ending it; climbs again by itself
once pedal frees up.

Evidence, the toy (hover 500 m, "move up" 2 m/s, right-pedal stop varied) against the ticket's
own reproduction: 0.53 climbs ~1.05 m/s, 0.51 ~0.35 m/s, steady, never notice; 0.50 holds at
0.00 m/s, 0.48 sinks ~0.7 m/s, both notice once ~3 s in — none end the move. Also on the toy:
pedal returning mid-move (climbs again, no second notice); repeated "move down" through the real
`law_apply_goal`; the stop from four start heights (15.2–15.3 m); "speed 20"/"60" below 15 m
(stands / ends "speed"); baro, "move up", "hold", "speed 120" (baro at the height reached);
descent to 0 with pedal in hand (no D14-8, sink under 1 m/s at ground, goal never under 0); a
pedal-out at 1–5 m (D14-8 still fires).

Both readings pass through `schema/flight_control.py`; the count is 0,
never null, from a take on (`test_the_no_right_pedal_readings_reach_the_api`).

Checks: body-layer 4732 passed/4 xfailed; aircraft-layer 2143 passed/6 skipped/16 xfailed/9 failed:
the 7 digest tests (digests as before BL-B180), `test_close_during_a_blocked_accept_ends_the_loop_cleanly`
(fails before it too), and one accept test failing only under parallel load. ruff, mypy,
`check_rules.py` clean. Command map: restamp only.
