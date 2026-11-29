### Performance Review

This batch (BL-16 lift-vector law, video game add-on: Petrobrain for DCS World, Mi-24P
flight-control law reviewed here is a simulated game system). Tip reviewed: `53924c79`, diff range
`7c55310d..53924c79`, the 2026-11-29 fix batch (two-pass terrain look-ahead, protective caps, pedal-
margin grading, new trace/debug fields in `flight_control.lua`; small readback/speech/unit fixes in
`flight_control.py`/`flight_authority.py`/`effector_engine.py`). No hard real-time budget applies
yet (Petrobrain Runtime has not started); the bars are the standing ones from `plan.md`/prior
performance passes: no needless per-frame allocation, no redundant query, work gated to the
frequency it actually needs. Prior verdict: `performance-batch-2026-11-28.md` (APPROVED — MONITOR),
carried forward and re-checked, not assumed — it specifically asked for a re-measure of
`run_active_frame`/`run_flight_control`'s upvalue counts at the next stage touching cross-module
state.

Diff confirmed scoped by hunk headers (`git diff 7c55310d..53924c79 -- flight_control.lua`): every
hunk lands inside `law_terrain_w_floor`/`law_update` (lines ~1038–1858) or `format_trace_line`
(~3278) — `run_active_frame`, `run_flight_control`, `command_for`, `write_outputs` are untouched
this batch, so last pass's measurements of those functions still hold without re-deriving them.

### Findings

#### Terrain look-ahead now runs twice per `law_update` call — bounded, non-frame-rate, no allocation

- **Location:** `law_update` (`flight_control.lua:~1469` and `:~1489`), two calls to
  `law_terrain_w_floor` (`:1072-1091`) per invocation — one for ground-avoidance (protective),
  one for the routine AGL-goal case (U21).
- **Risk:** low. `law_terrain_w_floor` is a pure scalar loop over `terrain` (`ipairs`, no table/
  string construction inside the function — verified in the `luac5.1 -l` listing, zero `NEWTABLE`
  in `law_update`'s own 1500-instruction body except the pre-existing `next_state` `pairs`-copy at
  the top, unchanged from the prior pass). The list iterated is `fc_terrain.points`, hard-capped at
  `TERRAIN_RELAY_MAX_POINTS = 32` (`flight_control.lua:495`, mirrored by body-layer's
  `MAX_TERRAIN_POINTS` in `terrain_ahead.py`). So the new cost is at most 2×32 = 64 cheap scalar
  iterations, and only on the frames `law_update` actually runs — gated to `law_hz` (~30 Hz), not
  the ~140 Hz DCS frame rate (confirmed unchanged: `run_active_frame`'s `law_due` gate around the
  `measured.terrain` projection and the `law_update` call itself are untouched by this diff).
- **Action:** MONITOR. Doubling a bounded 32-point loop at 30 Hz is immaterial today; flag again
  only if `TERRAIN_RELAY_MAX_POINTS` is ever raised or a third pass is added to the same function.

#### New caps (`protective_accel_cap_mps2`/`protective_w_cap_mps`), pedal-margin grading, and `terrain_routine_binding` — scalar arithmetic, no new allocation

- **Location:** `law_update`'s `floor_binding`/`terrain_binding`/`terrain_routine_binding` block
  and the end-of-function `pedal_low_speed_regime`/`pedal_margin_frac` scaling and `w_ref` clamp
  (`flight_control.lua:~1172-1197`, `~1551-1632`, `~1830`).
- **Risk:** none credible. Every new term is `math.max`/`math.min`/one multiply/one `law_clamp`
  call over locals — confirmed directly: `law_update`'s own instruction range (lines 1420-1503 of
  the `luac5.1 -l` listing) still contains exactly one `NEWTABLE` (the pre-existing `next_state`
  copy), unchanged from the 2026-11-28 pass's own count. No new table, string, or closure
  allocation added this batch inside the hot per-30-Hz-tick function.
- **Action:** none.

#### `format_trace_line` field reorder — flag-gated, debug-only, no new cost

- **Location:** `format_trace_line` (`flight_control.lua:~3278`) — the diff only reorders which
  labels/args print in which position (fixing a label/value mismatch, defect 6), same field count.
- **Risk:** none. This function only runs when the per-frame trace flag is on — the standing
  MONITOR item from every prior pass (debug-only testing-aid cost, root `CLAUDE.md`'s framing),
  unchanged in shape by this batch.
- **Action:** none (carried-forward MONITOR, unaffected by this diff).

#### Lua upvalue/local budget — unchanged this batch, re-measured directly as the prior pass asked

- **Location:** `luac5.1 -p -l` on tip `53924c79`, measured independently (not inferred from the
  diff, since the prior pass's MONITOR explicitly asked for a re-measure):
  - `law_update`: **9/60** upvalues (unchanged from the 2026-11-28 pass), **145** named locals (up
    from 139 — the new `pedal_low_speed_regime`/`pedal_capped_low_speed`/`ground_asl`/
    `terrain_c_routine`/`w_floor_routine`/`terrain_routine_binding` locals), comfortably inside
    Lua 5.1's 200-local ceiling.
  - `run_active_frame`: **37/60** upvalues — **unchanged** from the 2026-11-28 pass (this batch
    touches no code in this function; confirmed by the hunk-header scoping above).
  - `run_flight_control`: **38/60** upvalues — **unchanged**.
  - `command_for`: 8/60 upvalues; `write_outputs`: 7/60 — both unchanged.
  - Module-level (`main` chunk) locals: **132/200** — unchanged (no new module-level locals added
    this batch; the new state — `pedal_low_speed_regime` etc. — is all function-local to
    `law_update`, not module-level).
- **Risk:** none now. The prior pass's concern was specifically that `run_active_frame` (62% of
  its ceiling) and `run_flight_control` (63%) were the fastest-moving functions toward the Lua 5.1
  hard ceiling; this batch adds nothing to either, so both stay exactly where the 2026-11-28 pass
  left them. `law_update` grew by 6 locals (139→145, 73%), still well clear.
- **Action:** MONITOR, same posture as carried forward — re-measure `run_active_frame`/
  `run_flight_control` again at the next stage that adds cross-module state merged into
  `measured`, since this batch's own changes happened to land in `law_update` instead and gave no
  new information about those two.

#### Body-layer additions (`blind_write` flag, `measured_ground_speed`, `PEDAL_BINDING_SPEECH_MAX_KMH` gate) — poll-rate, O(1), no allocation

- **Location:** `effector_engine._execute_switch_row`'s `if not effector_def.blind_write:` guard
  (`effector_engine.py:~503`); `flight_authority.decide_pedal_binding_speech`'s new ground-speed
  comparison (`flight_authority.py:~282`); `flight_control._as_optional_ground_speed_kmh`
  (`flight_control.py:~422`).
- **Risk:** none. A boolean attribute check, two `Optional[float]` comparisons, and one float
  multiply with a `math.isfinite` guard — all O(1), no allocation, called once per poll (body-layer
  polls at its own, far-lower-than-DCS-frame rate), not per DCS frame. Consistent with the prior
  pass's finding on this same poll-rate boundary.
- **Action:** none.

### Verdict
APPROVED — MONITOR

Every change in this batch — the second terrain-lookahead pass, the protective accel/w caps, the
pedal-margin grading, the new debug field, and the small body-layer readback/speech/unit fixes — is
either scalar arithmetic over existing locals, a bounded loop over an already-capped 32-point list,
or an O(1) poll-rate comparison. No new per-frame allocation, no new redundant query, no new
blocking work on any hot path; `law_update`'s own `NEWTABLE` count (one, pre-existing) is unchanged.
The Lua upvalue/local budget was re-measured directly as the prior pass's MONITOR asked:
`run_active_frame` (37/60) and `run_flight_control` (38/60) are untouched by this batch and remain
exactly where the 2026-11-28 pass left them; `law_update` grew modestly in locals only (139→145,
still well under 200). MONITOR carries forward unchanged — re-measure `run_active_frame`/
`run_flight_control` at the next stage that actually touches them, and watch `TERRAIN_RELAY_MAX_POINTS`
if it is ever raised given the look-ahead is now walked twice per tick. Nothing here blocks
Reviewer/Security/DoD.
