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
| move up | ground speed < 25 km/h | climbs 2 m/s, slower as right pedal runs out, never leaves the spot | "hold", "altitude …"/"climb …", "speed …" over 25 km/h, park/unpark, or "Unable, no right pedal." once genuinely blocked a moment (BL-B180 gap 3) |
| move down | ground speed < 25 km/h | sinks 2 m/s; said above 15 m AGL it stops itself at 15 m, only on actual arrival there, not a few metres early (BL-B180 gap 1); eases toward bare ground if never stopped, never below 0 (gap 6). Said at or below 15 m, or once already committed to the stop, it goes on down (U1) | "hold", the 15 m stop (word depends on whether the slide is still going, gap 5), "altitude …", "speed …" over 25 km/h, park/unpark |
| hold | anything moving, or < 25 km/h | comes to rest gently, then keeps that spot (~8 m), heading and height; error worked back slowly | a new goal |
| any of these above 25 km/h, nothing moving | — | "Unable, not in hover." | — |

A move up/down that ends without a height goal of its own (any "Ends when" cell above bar "altitude …"/"climb …") comes back to the player's own barometric reference, at the height reached, if he had one and it clears the 50 m floor; AGL otherwise (BL-B180 gap 4, `flight_law_one.hover_v_end_ref`).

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

## BL-B180 — Gaps closed (2026-12-22)

`body-layer/ROADMAP/BL-B180.md` filed six gaps against this feature after it merged; not closing
BL-B180 itself (left to the owner), this records what the fix did. Revision:
`worktree-agent-a93a9184ad35d43bc` after `e36692c2`, committed for harvest to
`feature/bl-b144-hover-gaps`.

| Gap | Fix |
|---|---|
| 1 — the stop fired a few metres early, and swallowed a repeat command | `M.hover_vertical` now splits committing to the stop (braking only, the plan's own stopping distance) from arrival (only now does it end); a repeat "move down" bypasses the stop outright once already committed, or already within `hover_down_bypass_margin_m` (2 m, `flight_profile.lua`) of it — his own call to go on, not a re-armed stop |
| 2 — a speed only cleared the slide, never the move up/down | `law_apply_goal`'s `ias_kmh` branch ends `hover_v` too when the result is above `PROFILE.lambda_hover_kmh` (the law's own 25 km/h, one source with the rule file's `HOVER_MAX_KMH`); at or below it the move stands |
| 3 — no feedback when the right pedal blocks a climb | new `step_hover_ped_limit`, debounced on `yaw_out_fast_s` (reused, D14-8's own debounce) against a flicker; `param.pedal_climb_blocked()` refuses "move up" at once, a new `hover_end` cause `"no_pedal"` ends one already running, both "Unable, no right pedal." |
| 4 — a move's end never gave back the player's own barometric reference | new `M.hover_v_end_ref(h_agl, prior_ref, floor_agl_m, offset)`, one function called from all five ends (the stop, "hold", the speed-above-hover-boundary case, "no_pedal", D14-8, and park/unpark/handover via a new cross-module getter, `flight_control.hover_v_end_ref`, for the one end with no law step of its own) |
| 5 — "Holding, fifteen metres." said while a slide was still going | the `hover-stop` trigger's "floor" branch now checks `param.hover() == "moving"` first: "Fifteen metres." if so, "Holding, fifteen metres." otherwise |
| 6 — an unbounded "move down" with no stop reached -16 m in the toy | `M.hover_vertical`'s ground-ease, past the committed-stop path: the rate eases toward 0 over the same stopping-distance window nearing bare ground, and `alt_goal_m` never reads under 0 — no stop, no ground detection |

No gap needed a player-visible choice BL-B180 left open; U1–U3 (unparking/pedal-out/stop-while-
sliding) all map straight onto the design above.

Touched: `aircraft-layer/dcs-export/Petrobrain/{flight_law_one,flight_control,flight_desired,
flight_profile}.lua`; `body-layer/config/rules/flight.lua`; `body-layer/src/{rules/actions.py,
belief/flight_control.py,belief/flight_authority.py,belief/effector_sequences.py}`.

Tests added, each shown failing on the pre-fix revision (`e36692c2`, in a throwaway comparison
worktree) before passing here: `test_flight_law_one_lua.py` (`M.hover_vertical`'s commit/arrival
and ground-ease directly, `M.hover_v_end_ref`'s floor/no-offset/no-prior cases, and
`step_hover_ped_limit`'s debounce against a slowly oscillating pedal margin, extracted the same
way `test_flight_control_lua.py` extracts a module-private local); `test_flight_control_goals.py`
(`law_apply_goal`'s repeat-"move down" bypass at several points — committed, within the margin,
clear of it — and the baro reversion on "hold" and a resulting speed, above and under the floor);
`test_flight_desired_lua.py` (the "mode" end's own reversion, the one path with a mocked
`flight_control.hover_v_end_ref`).

Checks: aircraft-layer full suite (8-way split, 2075 passed, 16 xfailed, the 7 known-stale bit-
for-bit digest tests and `test_close_during_a_blocked_accept_ends_the_loop_cleanly` failing
exactly as on the untouched baseline — all 7 digests compared byte-for-byte against the baseline
and identical, confirming no change to any path without a hover goal); body-layer full suite,
`tools/check_rules.py`, mypy (`src`, both subprojects) all clean. Command-map check reports stale
(the touched `flight.lua`'s hash moved) but no spoken word or pattern changed — the `⟵ new`
redraw owes nothing here; per the skill, the map only ever shows `experiment/codex`, so the
restamp itself waits for this to land there.

No deferred requirement; no open limitation beyond the command-map restamp above, which is
routine and not blocking.
