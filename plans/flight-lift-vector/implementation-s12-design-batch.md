### Implementation Summary

Sortie 12 design batch (`plan.md`, "Sortie 12 design batch (2026-11-30)"), built in the plan's
eight-stage order on `feature/bl16-lift-vector-law` (worktree reset from a stale `origin/HEAD` to the
expected tip `86e1d97f`). Petrobrain is a hobby add-on for the DCS World video game; every system
named here is the simulated Mi-24P.

Commits, in order:

| commit | content |
|---|---|
| `03bfcb5f` | stage 1, trace fields (item 7) |
| `4d1df627` | stage 2, routine rate band, sink wall, collective floor (item 1) |
| `a6d53a97` | stage 3, climb and speed share the power (item 2) |
| `c79f4f24` | stage 4, items 3 and 5 |
| `922a615b` | stage 5, two-slope pedal feed-forward (item 4) |
| `88fa3dd8` | stage 6, HOLD/FOLLOW and U38 (item 6) |
| `5812da35` | trace fix: `tf_offset` read a key the law never writes (a stage-6 slip) |
| `a240f959` | U40(b) collective-step calibration flag (testing aid, its own commit) |
| `e2a5e4d5` | stage 7, docs, IAS wording, U38 risk line, card |

**Stage 0 (the ground), checked against the code at `86e1d97f`:**

| assumed from step 1 | found |
|---|---|
| a floor or terrain branch can only raise the vertical demand | terrain: yes (`math.max`). **Floor: not strictly.** `floor_binding` *replaces* `a_ref_final` with `a_required`. Above the floor `a_required` > `alt_accel_cap` > 0, so it never pulls down. But below the floor (`margin_now` floored at 0.1 m) a tiny sink gives `a_required ≈ 0`, which can replace a larger climbing shaper demand. Judged as not the row's intent (Cause A, the pull-down). Not changed: it is protection, and the row's remedy is "stop and report". Reported here. |
| tilt feed-forwards floored; `phi_d` clamped to the bank limit | yes (limit + `phi_i_bound_deg` trim allowance, per the A+B pass) |
| routine `a_u_d` bounded about ±0.3 g | −0.3 g … **+1 g**. The plan's fallback applies: the sink wall's own contribution is clamped to 0.3 g (`SINK_WALL_MAX_G`) |
| ball terms weighted down at low load factor | yes (`law_ball_weight`) |
| governor "capped" cannot turn a climb into a descent | yes, already the exact form |

Construction sites re-grepped: one `law_init_at_take`; `law_apply_goal`'s altitude branch; the break
settle in `law_update`; five `fc_law = nil`. The split added none.

### Files Changed
- `aircraft-layer/dcs-export/Petrobrain/flight_control.lua`:
  - new helpers: `law_profile_num`, `law_routine_rate_band`, `law_power_balance`,
    `law_speed_trim_rate`, `law_pedal_from_collective`, `law_terrain_follow` (with
    `_deadband` and `_rise_ahead`), and the testing-aid `law_collective_step_cal`;
  - edits to `law_altitude_shaper`, `law_speed_shaper`, `law_update`, `law_apply_goal`,
    `law_init_at_take`, `law_pedal_feedforward_rate` and `format_trace_line`;
  - the take site and the load-time calibration flag.
- `aircraft-layer/dcs-export/Petrobrain/flight_profile.lua`: 22 new fields, plus
  `k_stick_from_collective` 0.3 → 0.1. Every comment names its source and range. By item:
  6 + 4 + 6 (items 3 and 5) + 2 + 4 = 22. That is the plan table's 21 new rows (its 22nd row is the
  changed `k_stick`), plus `terrain_follow_settle_mps` (deviation 9, below).
- `aircraft-layer/tests/test_flight_control_law.py`:
  - every new field added to the hand `_PROFILE`, at its off or inert value;
  - a coupled toy plant (`_S12_PLANT_LUA`) with optional power ceiling, yaw and terrain;
  - off-switch digest helpers;
  - six new test classes;
  - test edits, below.
- `aircraft-layer/tests/test_flight_control_lua.py`: the second hand profile, mirrored; the trace
  test class; the calibration-flag class.
- `aircraft-layer/CLAUDE.md`, `body-layer/ROADMAP/BL-16.md`, `plans/flight-lift-vector/plan.md`
  (the U38 line in Risks & Unknowns), `docs/acceptance/2026-12-01-bl16-s12-design-card.md`.

### Decisions and deviations (each also in its commit message)

1. **Band clamp keeps the reference consistent (item 1, not in the plan text).** When the band
   clamps `w_ref`, `a_ref_final` becomes the reference's real acceleration that step. Before this,
   in the toy plant, a 100 m climb held `a_u_goal_s` at +2.0 m/s² for 6 s against a `w_ref` pinned
   at 8. That feed-forward drives the real aircraft past the band.
2. **The routine look-ahead's rate is capped at the band top (item 1).** This is the plan's "the band
   applies to FOLLOW too", applied at the source. Without it the branch kept binding, and so kept
   snapping `h_ref` to measured, for a rate the band then removed. It stalled the pinned Cause-A
   level-off test at 264 m.
3. **The routine collective floor lands exactly on −0.5.** Above the floor, the step is cut to land
   on it. At or below the floor the rate is clamped to ≥ 0. A floor of −1 is the travel stop, which
   the anti-windup already owns, so −1 is inert. That is the hand profile's value.
4. **Out-of-range profile values are not clamped to the comment's range except where the plan names
   the clamp.** The plan names: sink target ≤ ceiling, shares to [0.2, 0.8], the min share to
   [0, 1], and `uc_floor` to [−1, 1]. A non-finite value falls back to a stated value. The fallbacks:
   - the sink target and ceiling fall back to 10 (the user's ceiling);
   - the climb target to 8;
   - the approach fraction to 0.5, its conservative end;
   - `k_speed_i` to 0 (off);
   - each deadband to 0 (off).

   Reason: the hand test profiles make terms inert with out-of-range values (rates of 1000, an
   approach fraction of 1e6).
5. **`w_target` reads the measured height to go, not `h_ref` (item 2).** Under the governor's lead,
   `h_ref` ran 67 m ahead of the aircraft in a 30 s power-limited climb, and the balance released
   the acceleration that early. In HOLD it reads the height above the datum.
6. **Main-loop requirement 1: a forced speed-up is never scaled.** In code, `accel_scale` is set to
   1 whenever either pedal speed-up trigger fires. The trigger conditions moved to the top of
   `law_speed_shaper`; their logic is unchanged. Two tests, each with a counterfactual. Removing the
   exemption in a copy turns both red.
7. **`law_pedal_feedforward_rate` keeps its signature (item 4).** `u_c_before` and `dt` are
   trailing optional arguments, because a pre-existing test calls the old shape. The rate is
   computed once and both sites read it (the plan's "computed once").
   - On one side of the knee: that side's slope × rate. This is the old expression exactly when the
     slopes are equal, which gives a bit-identical off value.
   - Across the knee: `(f(after) − f(before))/dt`.
8. **HOLD/FOLLOW wiring (item 6).**
   - The stay/leave decision is made before `err_h`, so the `h_ref` shift reaches the shaper in the
     step it leaves HOLD.
   - Floor/terrain and pedal bindings leave HOLD in the same step, at the points where they become
     known; their own `h_ref` snap makes the shift moot.
   - `tf_offset` is stored, because `law_apply_goal` has no `measured`. It uses `tf_offset` to put a
     HOLD-frame `h_ref` back into AGL for three things: a new goal, the break entry height (the
     break floor must read true AGL) and the climb test.
9. **`terrain_follow_settle_mps` (1.0 m/s, not a plan number) on HOLD entry.** This is the plan's
   "settled". Without it, the toy plant entered HOLD at 3.6 m/s of sink on its way through the 3 %
   band and left 3 s later, which failed the plan's own one-change-per-5-s test.
10. **U38 is applied at every goal height.** It works by raising the protective gate's baseline by
    `floor_relief_deadband_frac × F_eff`; the clearance is unchanged. Above 50 m it filters only
    points that would not bind anyway.
11. **U40(b) calibration (testing aid).**
    - The flag file is spent on reading (`os.rename` to `.used`). If the rename fails, it does not
      arm.
    - Every take in that session runs one ±0.3 sequence once settled at ≥ 300 m.
    - The step sizes, times and abort heights are module literals, since nothing in normal flight
      reads them.
    - Off is bit-identical: the stage-6 golden recording still matches, not re-recorded.
12. **Trace:**
    - 22 fields after `ball_w=`; `h_m`, `terrain_binding` and `n_meas` were already there from step
      1.
    - `alt_ref` is the goal's `agl`/`baro`.
    - Increments (`ped_ball_i`, `ped_ff`) are per step; `ped_ball_p` and `ped_yaw_damp` are
      positions.
    - U40 adds `cal_phase` and `cal_trim` after them.
    - A wrapper on `string.format` in the test pins the specifier/argument count (Lua drops a
      surplus argument silently).

### Test edits (existing tests), each with its reason
- **`TestM3OrdinaryClimbTradesSpeedNoTerrain`**, rewritten as the plan directs. The plain climb now
  asserts the opposite (no yield). R1-a's three worked cases run under floor protection, where speed
  still yields.
- **`TestCollectiveHoldsAltitudeInABankedTurn`**, two tests rewritten. **Not named by the plan; this
  is a test-list miss.** They asserted that pitch picks up the slack from any shortfall (routine
  `theta_speed_give`), which item 2 removes. They now assert that routine flight lets height give
  and does not trade the nose.
- **`TestSortie12GoalReversalReplay`**:
  - the reversal trigger moved 496 → 490 m: with the 8 m/s band the reference already brakes by
    496, so the scenario's own "still climbing > 3 m/s" precondition failed;
  - `k_speed_i = 0` in its driver: its plant holds airspeed constant against a goal 9 km/h faster,
    and the speed integral wound the nose to −15°.

  Every response assertion is unchanged and green: lowest height 295 m (was 277), peak sink 7 m/s.
- **`TestSortie12TerrainBranchOnlyRaises`**: U38 is off in its driver. Its flat ground is 1 m of
  relief, which U38 ignores, so "never bound" became vacuous. That table tests the Cause-A trigger
  shape.
- **`TestBlB147SplitIsBehaviourPreserving`** (golden), re-recorded at stages 1–6. Its docstring now
  says so. Each commit lists the keys added and changed.

### Tests Added
- `TestFlightTraceLineS12Fields` (4): field order, old leading labels by position, the format/argument
  count, every field non-nil when active. The last one is red on the old `dbg_tf_offset` key.
- `TestS12RoutineDescentBand` (15): descents 300 → 100 at 100/150/200/250 km/h; goal at the floor;
  the sink wall; the VRS caps; rotor-RPM rank; floor-binding authority; the break's held collective;
  the post-break arrest. 12 are red on the stage-1 law. That law, in this plant: reference 12–19 m/s,
  lever −1.0, lowest 73–83 m.
- `TestS12ClimbAndSpeedTogether` (18):
  - the balance table;
  - climb with power to spare, and power-limited sharing — fractions 0.43 / 0.39, `v_ref` +28 km/h in
    10 s where the pre-batch law crept 0.2 km/h/s;
  - the spool-up shortfall, with a counterfactual;
  - the governor form;
  - a level acceleration out of power;
  - both forced speed-ups never scaled (main-loop requirement).
- `TestS12PitchOnSpeedChange` (20): off-switch digest vs `a6d53a97`; deceleration onset; the
  150 → 250 comparison; speed settling (and its control); the clamp; the oppose guard; the freeze
  table; break freeze; hover bit-identity.
- `TestS12PedalTwoSlopes` (9): the plan's three numbers; 1000 knee crossings (red with the slope
  picked by side); hover; off digest vs `c79f4f24`; level-off heading vs the one-slope law.
- `TestS12TerrainFollowTenPercentRule` (12):
  - rolling ground level; rise; fall; band edge;
  - goal, break and floor leave HOLD in the same step; baro or off; non-finite ASL;
  - off digests (item 6 and U38) vs `922a615b`;
  - U38 small bumps, with a counterfactual, and a real rise.
- `TestS12CollectiveStepCalibration` (3) and `TestCollectiveStepCalibrationFlag` (2).

### Checks (aircraft-layer only; body-layer docs file touched, no body-layer code)
- `ruff format --check .`: pass, except the known `research/2026-10-06-unit-id-join-reduce.py`
- `ruff check .`: pass, except the same file's known `EXE001`
- `cd aircraft-layer && mypy src`: no issues (29 files)
- `luac5.1 -p` on every `dcs-export/*.lua` and `dcs-export/Petrobrain/*.lua`: pass
- `pytest tests -q -n auto`: **1545 passed**
- GETGLOBAL: no batch helper reads as a global. One new global read: `os` (stdlib `os.rename`, inside
  the calibration flag's load-time `pcall`).

**Locals** (`luac5.1 -l -l`, header line; before = `86e1d97f`, after = final):

| function | before | after | upvalues before → after |
|---|---|---|---|
| `law_update` | 132 | **141** | 17 → 23 |
| `law_altitude_shaper` | 49 | 67 | 3 → 8 |
| `law_speed_shaper` | 21 | 24 | 1 → 1 |
| `law_heading_shaper` | 23 | 23 | 4 → 4 |
| `law_pedal_margin` | 12 | 12 | 2 → 2 |
| `law_apply_goal` | 12 | 13 | 1 → 2 |
| `law_init_at_take` | 32 | 32 | 7 → 7 |
| `law_pedal_feedforward_rate` | 7 | 13 | 2 → 4 |
| `format_trace_line` | 8 locals, 91 slots | 8 locals, 115 slots | 1 → 1 |

New helpers: `law_routine_rate_band` 9 locals, `law_power_balance` 11, `law_speed_trim_rate` 9,
`law_pedal_from_collective` 6, `law_terrain_follow` 6, `law_terrain_follow_deadband` 3,
`law_terrain_follow_rise_ahead` 4, `law_collective_step_cal` 12, `law_profile_num` 2. None is near the
150-local or 45-upvalue stop line. `law_update` was at 143 mid-stage 4; two item-3 locals were inlined
to bring it back.

Pruned: in `flight_control.lua`, three stale U22 sentences:
- the governor's "every climb trades speed";
- the yield's "No special-casing by cause";
- `law_speed_shaper`'s header claim that every comment below is unchanged.

In `aircraft-layer/CLAUDE.md`, one U22 clause.

### Notable Discoveries
- **The plan's toy-plant expectations did not all hold. Each one is recorded in its test's
  docstring:**
  1. **Goal at the floor (A2):** the floor trigger still fires in the last metre (the aircraft lags
     its reference). A pre-existing chatter between `floor_binding` and the routine shaper follows:
     the floor branch snaps `h_ref` but not `w_ref`, so the height creeps ~2 m below the goal. The
     pre-batch law does the same (47.4 m for 50). The plan's "trigger to build the floor-binding
     feed-forward" is a dip of more than 10 %; this creep is inside that line.
  2. **The 250 → 150 overshoot is not red on the pre-item law in this plant.** It overshoots by
     3°, not sortie 12's 11°. The onset rate is the measurable difference (0.88 → 0.33 °/step).
     Item 3 also raises the nose **target's** peak by ~2°: the nose-up jerk limits `a_f_goal_s`, but
     `v_ref` keeps falling at the full rate, and the speed-error term makes up the difference. This
     is finding 4's "the nose and the speed reference disagree", on the deceleration side. Worth a
     look if block E still feels strong.
  3. **150 → 250 differs from today's law by 1.28°, not ≤ 1.** 0.86° comes from the stick-trim
     clamp, which acts both ways, and 0.65° from `k_stick` 0.3 → 0.1.
  4. **The plan's "rise ahead: AGL never below 90" cannot be met by any version of the law in this
     plant.** The pre-batch law dips to ~72 m over a 30 m rise at "altitude 100" too. **This is a
     pre-existing defect.** The routine look-ahead's `a_ref_h >= 0` gate (sortie-11 fix) closes after
     one step of early climb in level cruise: `w_ref` goes positive, `a_ref_h` turns negative and
     the gate closes. So "climbs early for the rise, as today" does not happen at a constant AGL
     goal. This bears on block H and on M3's design.
  5. **Leaving HOLD steps `a_u_d` like a 10 m altitude command** (~2.0 m/s², ~0.04 collective), not
     the plan's ≤ 0.6 / ≤ 0.02. At lambda = 1 `a_u_goal_s` has no jerk ramp, so the "S-curve"
     starts at the cap. Asserted against an ordinary command instead.
  6. **HOLD's datum is the ground beneath at entry.** Entering on a crest or in a dip of ±8 m relief
     puts the level path 8 m off centre, and the opposite dip or crest leaves HOLD. In the toy plant
     this cycled HOLD/FOLLOW every ~35 s. A mean-ground datum would avoid it, but it is not in the
     plan.
  7. **At "altitude 40" over ±3 m sinusoidal relief, protection and HOLD chatter** (20 mode changes in
     30 s in the toy plant). The goal equals `F_eff` there, so FOLLOW over falling ground trips
     `floor_binding`. Peak-to-trough relief of 6 m is past U38's 4 m line. The plan's "±3 m relief"
     test is read as bumps up to 3 m high, and with that reading it holds.
- **Floor branch replace vs max** (Stage 0, row 1): see the table at the top.
- **Pedal-capped forced speed-up and the balance were already exclusive in practice.** The speed-up
  pushes `v_ref` after the scaled `dv_ref`. The explicit gate also stops the nose feed-forward from
  being scaled in that state.
- **A test fixture that holds airspeed constant cannot coexist with a speed integral** (the
  reversal replay). Any future plant that freezes a channel the law integrates on needs that
  integral off.

**Coupled constants to know about (not guarded):**
- `routine_descent_rate_mps` ≤ `routine_descent_rate_max_mps` (the law clamps it);
- `terrain_follow_release_frac` < 1 (otherwise HOLD enters and leaves on the same number);
- `routine_power_share_accel` and `routine_accel_min_share` together set the balance floor;
- `goal_jerk_nose_up_mps3` = `goal_jerk_edge_mps3` is its off value;
- `k_pedal_from_collective_rate_fast_up` = `_fast` is item 4's off value.
