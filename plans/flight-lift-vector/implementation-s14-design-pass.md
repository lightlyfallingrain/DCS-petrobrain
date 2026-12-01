# Implementation: the sortie 14 design pass (2026-12-01)

Petrobrain is a hobby add-on for the DCS World video game. Everything below is the simulated
Mi-24P's mode 1 flight-control law in that game. Nothing here controls real hardware.

Spec: `plan.md`, "Sortie 14 design pass (2026-12-01)", through "Answers (user, 2026-12-01)":
U48 yes (5 %), U49 track only (±100 m), U50 yes. Branch `feature/bl16-lift-vector-law`. Base
`54df7caa` (`feabf8cb` plus a docs-only alignment note). This agent's worktree first came up on
`main`, which had diverged from the base, so it stopped there. The dispatcher then authorised
moving the agent branch to `54df7caa`. That branch had no unique commits, so nothing was lost.

### Implementation Summary

| commit | stage |
|---|---|
| `3241b490` | 1. Item 2 (a) follower re-base and (b) `max` in the floor branch |
| `dc94a1d8` | 2. Item 3: the one-way window stays open until the break ends |
| `008681b2` | 3a. Item 1 mechanism (`law_terrain_rise_rate`, `w_tf`, lateral offset, trace), window 0 |
| `b1a4243e` | 3b. Item 1: `terrain_follow_window_s` 4.0; review finding 2's xfail removed |
| `2b8d8b03` | 4. U48: arrest line 5 % under the floor; the five plan-named tests rewritten |

**Item 2 (a).** `law_update`, at the follower. `vff_rebase = not a_ref_is_plain_shaper` is stored
on the state. On a step where it is set, or where it was set on the step before, the follower
takes its target directly and adds nothing to the candidate. Power-limited, floored and break
closures still track as before.

**Item 2 (b).** The floor branch now sets `a_ref_final = max(a_ref_h, clamp(a_required, ±cap))`.

**Item 3.** `one_way_window` loses `and s_turn >= break_s_turn_peak - 0.02`. The window now runs
from the roll-in peak to the end of the break.

**Item 1.**
- **The helper.** `law_terrain_rise_rate(terrain, ground_asl, v_f, profile)` is a new pure
  function, exported for tests. It uses only points within the half-width of the track. A point
  with no lateral value counts as on the track. The ground at `v_f × T` is interpolated between
  the counting points around it, and the ground beneath sits at distance 0. If the grid ends
  sooner, it uses the farthest point over that point's own distance. Rises only. It returns 0
  when: the window is ≤ 0, there is no grid, `terrain_lookahead_enabled` is false, the speed is
  under `terrain_min_speed_mps`, or the speed, the ground or any point value is non-finite.
- **`w_tf` in `law_altitude_shaper`.**
  - Target: 0 in HOLD, in a break, for a baro goal, and when `asl_valid == false`. Otherwise the
    helper's value.
  - It is clamped to `[0, w_hi]` and slewed at `alt_accel_cap_routine × dt`.
  - The shaper damps `w_ref − w_tf_prev`. The change in `w_tf` is added to `a_ref_h` before the
    routine-cap clamp.
  - The braking ceiling bounds `w_ref − w_tf`, and `h_ref` integrates `w_ref − w_tf`.
  - `w_target` adds `w_tf`.
  - Every `w_tf` term is applied only when it is non-zero. Over flat ground the law is the
    shaper's bit for bit, because `−0.0 + 0.0` would otherwise print `0` where the golden has
    `-0`.
- **Removed.** `terrain_c_routine`, `w_floor_routine`, the gated routine branch, its band cap,
  `terrain_routine_binding` (from `a_ref_is_plain_shaper`, the `h_ref` snap and `w_target`), and
  `goal_asl`.
- **Band.** `law_routine_rate_band` and the U43 sink cap moved up so `w_tf` can use `w_hi`. Both
  are pure, so nothing else changes.
- **Projection.** `run_active_frame` adds a third element to each point:
  `dz·nose_x − dx·nose_z`, positive to the right.
- **Trace.** `terrain_routine=` is now `w_tf > 0`, and `w_tf=` is appended after `cal_trim=`.
- **State.** `law_init_at_take` gains `w_tf = 0.0` and `vff_rebase = false`.

**U48.** Outside a break, `floor_for_arrest` is `f_eff × (1 − dip)`, where
`dip = clamp(law_profile_num(floor_dip_tolerance_frac, 0), 0, 0.1)`. A break keeps
`break_floor`.

**Profile** (`flight_profile.lua`):

| constant | value | off value |
|---|---|---|
| `terrain_follow_window_s` | 4.0 | 0 |
| `terrain_follow_half_width_m` | 100.0 | none |
| `floor_dip_tolerance_frac` | 0.05 | 0 |

Each comment names its source and range. aircraft-layer has no loader, so these are ordinary
profile fields. They are behaviour-affecting and would want the tuning mechanism if
aircraft-layer grows one.

**Cross-key couplings** (none guarded):
- `terrain_follow_window_s` × `terrain_min_speed_mps` sets the shortest reach.
- `terrain_follow_half_width_m` is meant to be half body-layer's grid column spacing (200 m).
  That is a cross-subproject coupling with nothing holding it.
- `floor_dip_tolerance_frac` with `floor_relief_deadband_frac`: both are "10 % for the floor"
  family, but they act on separate gates.

### Measured (toy plant `_S12_PLANT_LUA`, shipped profile; direction and size only)

**Item 1, re-run on the U46/U47 tip.** "now" is the law at `dc94a1d8`. Lowest / highest AGL,
goal 100 unless stated.

| scenario | now | T = 4 s (shipped) | T = 2 s | T = 0 | plan, T = 4 |
|---|---|---|---|---|---|
| 30 m over 300 m, 200 km/h | 77.3 / 101.9 | **91.5 / 111.0** | 97.2 / 104.5 | 72.3 / 106.1 | 91.5 / 111.0 |
| 30 m over 600 m | 79.2 / 105.2 | **92.0 / 105.5** | 96.0 / 102.9 | 78.3 / 105.5 | 92.0 / 105.5 |
| 30 m over 1200 m | 88.8 / 101.4 | **95.0 / 102.7** | 97.4 / 101.5 | 88.5 / 103.8 | 95.0 / 102.7 |
| 30 m over 300 m, 120 km/h | 77.8 / 105.4 | **91.7 / 107.5** | 96.5 / 104.0 | 76.2 / 105.8 | 91.7 / 107.5 |
| goal 200, 60 m over 600 m, 250 km/h | 156.9 / 206.0 | **185.3 / 213.2** | 195.2 / 205.8 | 151.1 / 211.5 | 185.3 / 213.2 |
| 30 m cliff | 71.5 / 106.1 | **90.2 / 119.7** | 78.4 / 108.1 | 70.0 / 106.3 | 90.2 / 119.7 |
| 100 m over 1000 m | 59.3 / 120.0 | **89.1 / 119.0** | 95.6 / 119.0 | 56.7 / 119.0 | 89.1 / 119.0 |
| 200 m over 1000 m | 58.8 / 165.9 | 69.7 / 165.1 | 75.6 / 165.1 | 58.6 / 165.1 | 69.7 / 165.1 |
| rolling ±15 m over 1500 m (after 10 s) | 76.9 / 123.1 | 89.6 / 118.2 | 91.0 / 118.1 | 76.9 / 123.1 | 89.6 / 118.2 |
| descent 200 → 100 on 5 % upslope, at 120 s | 77.9 | **100.0** | 100.0 | 77.6 | 100.0 |
| climb 128 → 265, ±8 m rolling, 150 km/h, highest | 273.5 | 272.8 | — | — | 277.0 |
| 8 m bump (stays in HOLD) | 92.0 flat | 92.0 flat | 92.0 | 92.0 | 92.0 flat |
| goal 50, 30 m over 600 m | 49.8 / 69.5 | 49.8 / 69.5 | 49.2 / 69.5 | 49.8 / 69.5 | 49.8 / 69.5 |

- Every T = 4 row matches the plan's to 0.1 m except the rolling climb.
- On that row the plan has 272.7 → 277.0 (a small rise) and here it is 273.5 → 272.8 (a small
  fall). Both are within 4 m and far under the bound. The plan's scenario is not on file;
  `_S12_ROLLING_GROUND_LUA` (±8 m, 2000 m) reproduces its "now" number.
- `w_tf` was never negative in any row.

**Item 2** ("altitude 50", 200 km/h).
- **Ten minutes from a take 0.05 under trim:**

  | | floor protection on | rising edges | lowest |
  |---|---|---|---|
  | before | 54.3 % | 318 | 47.89 |
  | (a)+(b) | 6.6 % | 37 | 49.58 |
  | + U48 | 0 | 0 | 48.77, the take's own dip; 49.91 after the first 20 s |

  The plan has 54.2 % / 660 / 47.41 and 5.7 % / 14 / 49.61. It also has 0 at 5 %.
- **Gust, 6 s, 30 s after it ends:**

  | gust | before | (a)+(b) | + U48 |
  |---|---|---|---|
  | −3 m/s | 47.86 | 49.78 | 49.70 |
  | −6 m/s | 49.82 | 49.59 | 48.93, still settling; 50.09 at 45 s |

  Lowest heights with U48: 47.19 and 46.37. The plan's lowest heights with the dip at 5 % are
  47.2 and 46.3.
- **Bind and release, frozen aircraft.** The follower's net contribution 4 s after the release:
  −0.81 of collective before, +0.076 after. On the first step after the release it is −0.027
  before and exactly 0 after.

**Item 3** (180° break from 300 m, 217 km/h; bank sink 9 / 12 m/s; break floor 200 m).

| bank sink | lowest | collective at end | fastest drop | highest in the 20 s after |
|---|---|---|---|---|
| 9, before | 199.72 | 0.188 | 0.80 /s | 207.4 |
| 9, after | 199.72 | **1.000** | **0.27 /s** | 227.9 |
| 12, before | 199.41 | 0.280 | 0.58 /s | 206.7 |
| 12, after | 199.62 | 1.000 | 0.27 /s | 223.3 |

The plan has 199.5 / 0.16 / 0.80 → 199.7 / 1.00 / 0.27 for the 9 m/s row, and 209.4 → 231.8
after roll-out. Item 3 alone changed no digest, as the plan said.

### Lua limits (`luac5.1 -l -l`), base `54df7caa` → tip

| function | base | tip | plan |
|---|---|---|---|
| main chunk locals | 168 | **169** / 200 | 168 → 169 |
| `law_update` | 143 | 145 | "adds none" |
| `law_altitude_shaper` | 69 | 73 | "trades three for three" |
| `law_terrain_rise_rate` (new) | — | 23 | — |
| `run_active_frame` | 28 | 28 | — |
| largest upvalue count, any function | — | 38 / 60 | — |

- `law_update` +2: `vff_rebase` and `vff_rebased`.
- `law_altitude_shaper` +4. Removed (5): `goal_asl`, `terrain_c_routine`, `w_floor_routine`,
  `terrain_routine_binding`, `a_ref_routine_capped`. Added (9): `w_tf_prev`, `w_tf_target`,
  `w_tf_band`, `w_tf_step`, `w_tf`, `w_agl_prev`, `w_agl` ×2 (block-scoped) and `dip`.
- The `GETGLOBAL` list is identical at base and tip (`luac5.1 -l -p | grep GETGLOBAL`). It holds
  stdlib, `Lo*`/`GetDevice`, and Export.lua's own core helpers, as before.

### Files Changed
- `aircraft-layer/dcs-export/Petrobrain/flight_control.lua` — everything above.
- `aircraft-layer/dcs-export/Petrobrain/flight_profile.lua` — three constants.
- `aircraft-layer/tests/test_flight_control_law.py` — the hand profile gains the constants.
  Five tests rewritten (below). Golden re-recorded twice; U38 and item 6 digests re-recorded.
- `aircraft-layer/tests/test_flight_control_law_s14_2026_12_01.py` — new tests for every item.
- `aircraft-layer/tests/test_flight_control_law_review_2026_12_01.py` — finding 2's strict xfail
  removed.
- `aircraft-layer/tests/test_flight_control_lua.py` — the hand profile gains the constants; new
  tests for the projection and the trace field.
- `aircraft-layer/CLAUDE.md` — one sentence in the M3 paragraph on the routine early climb.

### Tests Added (s14 module unless named)
- Item 2:
  - gust recovery at −3 and −6 m/s;
  - ten minutes without a sag;
  - the follower's net contribution across a bind and release is 0;
  - a bind never lowers the shaper's demand.

  These hold U48 at 0, because they test item 2 alone.
- Item 3: a break that needed floor protection never has its collective lowered by the hold
  before the break ends (9 and 12 m/s).
- Item 1, helper: the mean rise over the window, a short grid, rises only, track only, six
  non-finite points, five bad ground or speed values, and window off, negative, NaN or missing.
- Item 1, `w_tf`: acts over a rise and is never negative; window 0 keeps it at 0; a baro goal
  gets none; a break slews it to 0 and it never rises there; it stays 0 in HOLD over an 8 m
  bump; it stays exactly 0 in a commanded climb over flat ground.
- Item 1, shipped value: the three 30 m rises (over 90 m, and under 115/110/110 m); the upslope
  descent within 10 %; the rolling climb ≤ 5 % + 8 m past the goal.
- `test_flight_control_lua.py`: the projection's lateral offset (heading 090, left and right);
  `w_tf=` is the law's last field and `terrain_routine=` matches it.
- U48: ten minutes give 0 edges and stay ≥ 45 m; gust dips stay ≥ 45 m and are back within 1 m
  by 45 s; the line is under the floor outside a break only; the off value restores U38's
  pre-U48 digest, with non-finite or negative read as 0 and values above 0.1 held at 0.1.

**Rewritten.** Each rewritten test was confirmed red on the pre-change law, then green.
- `TestU21RevisedGroundOnlyTerrainGate::…genuine_upslope…`: now on `w_tf`, with a gentle and a
  steep (over-band) slope.
- `TestFloorProtectionGeneralCase::test_a_plain_altitude_command_to_the_floor_arrests_a_developed_sink`:
  margin to the arrest line, three sinks × dip 0.05 and 0.
- `TestFlyLikeThePilotU31DecouplesTriggersFromRoutine::test_floor_binding_engages_at_the_same_height_regardless_of_u31`:
  entry 68 m (line + 30) and the twin at 70 m.
- `TestS12RoutineDescentBand::test_floor_binding_runs_with_protective_authority`: 3.24 against
  the line, 4.05 against the floor.

**Counterfactuals run** (scripted mutate, run, restore, checked by sha256):
- **Item 1.**
  - Each of the baro, HOLD and break gates removed: its own test went red.
  - Window check removed: the `-1.0` case went red.
  - Lateral filter removed: red.
  - Point-finite checks removed: 4 of 6 cases red.
  - Ground/speed checks removed: only the `v = inf` case red; see Notable Discoveries.
  - Rises-only removed: red.
  - Slew removed: both upslope cases red.
  - A target coupled to `w_ref`: the flat-ground climb test red.
- **Projection.** Sign flipped: red. Element dropped: red.
- **Trace.** `w_tf` printed as nil: red.
- **Item 2.** (a) alone fails the `max` test; (b) alone fails the gust, ten-minute and
  follower tests.
- **Item 3.** Both cases red on the stage-1 law.
- **U48** (on `b1a4243e`): five red. These are the three U48-specific tests, the −6 m/s/0.05
  general case and the 3.24 case.

### Checks (aircraft-layer)

The worktree has no venv, so I used the main checkout's `aircraft-layer/.venv`. A temporary
`.venv` symlink let `fast-tests.sh` run; it was removed before committing.
- ruff format --check: pass (92 files)
- ruff check: pass
- mypy src (strict, from inside the subproject): pass (29 files)
- luac5.1 -p on every `dcs-export/*.lua` and `dcs-export/Petrobrain/*.lua`: pass
- `.claude/scripts/fast-tests.sh aircraft-layer`: 1573 passed
- full suite (`pytest tests -n auto`): **1674 passed, 0 xfailed**. Baseline was 1623 passed and
  1 strict xfail. The xfail now passes, and 50 test cases were added.

### Deviations and choices not fixed by the plan
1. **Hand profiles.** The plan says only that they "get the new constants".
   - Item 1's two constants mirror the shipped values (4.0, 100), like the M3 terrain constants.
     Window 0 cannot restore the removed branch anyway, and the existing
     `TestRoutineTerrainBindingDoesNotDefeatTheBrakingCeiling` then still passes unchanged.
   - U48 is at its off value 0. This keeps the U38 digest as a true pre-U48 recording; it is
     what `test_u48_off_value_restores_the_law_before_it` compares against. It also means
     `TestFloorProtectionGeneralCase` sets the dip explicitly rather than inheriting it.
2. **The item 2 ten-minute test.** The plan's "at most 30 edges" bound does not hold for (a)+(b)
   alone in the reconstructed scenario: 37 edges, and 498 for a take 0.1 under trim. The test
   asserts the height (> 49 m) for item 2. The U48 test asserts 0 edges, which is the plan's
   "with U48 at yes: zero edges".
3. **The −6 m/s gust** was not red before item 2 in this plant: it recovered to 49.82. With U48
   it is 48.93 at 30 s and 50.09 at 45 s, mid-settle. So the U48 gust test checks 45 s after the
   gust ends, plus the 10 % line.
4. **The −6 m/s general case at dip 0.05** needs no protection at all. The routine law stops it at
   39.96, 1.96 m above the 38 m line. That case now asserts protection stays out, where it
   asserted engagement before.
5. **The U31 rewrite** (entry 68 m with U48) also passes on the pre-U48 law, because the line
   moved by less than the margin's slack. It is not discriminating; the twin at 70 m keeps the
   original assertion.
6. **`w_target`** adds `w_tf`; the plan names the line but not the form. It replaces "the larger
   of the braking-ceiling rate and the look-ahead's".
7. **Beyond the plan text**, the helper honours `terrain_lookahead_enabled`, and the `w_tf` target
   is 0 when `measured.asl_valid == false`. That is finding 5's lesson: a failed ASL read makes
   the ground beneath read 0. A non-finite point zeroes the whole helper rather than being
   skipped, which is the plan's "the same as a missing grid".
8. **Re-record reasons differ from the plan's "the state gained fields".**
   - Golden: keys only. `vff_rebase`, then `w_tf`, with no value changed.
   - Item 6's digest changed in behaviour, even at window 0, because the removed branch used to
   fire over its rolling ground.
   - U38's changed with (b), then with item 1 through `w_tf`.
9. **`law_update` and `law_altitude_shaper` locals** grew by 2 and 4, against the plan's 0. All
   are well under 200.

### Comments pruned (`flight_control.lua`)
- Six comment blocks removed or rewritten with the code they described. These are the routine
  look-ahead's two U21-revision blocks and the sortie 11 gate paragraph, the "band applies to
  routine following" block, the `terrain_routine_binding` paragraphs at the `h_ref` snap and the
  dbg field, and `law_terrain_w_floor`'s "2. AGL-goal terrain-following".
- Dated material removed:
  - the U21 revision block (2026-11-29);
  - the sortie 11 gate block (2026-11-30). Its date and source note survive as a two-line pointer
    at the braking ceiling.
  - The user quote "A goal altitude is not terrain" (2026-11-29) is kept in `law_terrain_w_floor`'s
    header.
- Small edits:
  - "routine-terrain protection", the 3b comment's "routine-terrain frames", and the HOLD-entry
    "(no routine following binding)" now match the code;
  - the one-way window comment says it closes at the break's end.

### Notable Discoveries
- **LuaJIT masks NaN in `math.max`, depending on argument order.**
  - `math.max(0/0, 0)` is 0 in LuaJIT but NaN in DCS's Lua 5.1. So the helper's guards for a NaN
    ground or height cannot be shown red by the LuaJIT-run suite.
  - The guards are there for DCS. The `inf` cases are red-capable.
  - Agent memory: `feedback_luajit_math_max_nan_masks_missing_guard.md`.
- **The plan's prototype scenarios are not on file.** I reconstructed them by matching the "now"
  column. Heights reproduce, but edge counts are scenario-fragile. Agent memory:
  `feedback_plan_prototype_scenarios_are_not_on_file.md`.
- **A stale docstring I did not touch.** `TestRoutineTerrainBindingDoesNotDefeatTheBrakingCeiling`
  still passes, as a guard against the sortie-11 overshoot, but its docstring describes the
  removed `terrain_routine_binding` branch. I left it alone, because the brief limits test
  rewrites to the five; it wants a prose update.
- **`fast-tests.sh` in a venv-less worktree.** Its PATH fallback is used as `"$ROOT/$PYTEST"`,
  which breaks with an absolute path. The smoke step then reports a collection failure that is
  not one.
- **Milestone check.** U50's accepted climb after a 180° break that needed protection is about
  28 m in this plant. That is the card's watch item.

## Review fixes (review-2026-12-01-s14-design-pass.md)

Base `c04d67b9`. Required fixes 2, 3 and 4; from fix 1 only the recording test (1 (i)); optional
refinements 1-3. **No law behaviour change**: item 2 (a)'s follower re-base is untouched, the
user is deciding the overshoot (fix 1 (ii)). The one Lua code change is the helper's NaN-safe
last line, bit-exact on every digest test (below).

### Implementation Summary

- **Fix 1 (i), recording only.** `test_after_a_gust_at_the_floor_the_height_does_not_balloon_past_ten_percent`:
  the high side of the "altitude 50" gust, shipped profile, highest height from the gust's end to
  61 s ≤ 55 m. The 3 m/s case passes (52.14); the 6 m/s case is a **strict xfail** (57.42; U48 at
  0: 59.89; matches the review's table to two decimals).
- **Fix 2, prose.** In `test_flight_control_law.py`: the
  `TestRoutineTerrainBindingDoesNotDefeatTheBrakingCeiling` docstring now opens with what it
  guards today and keeps the sortie-11 account, with its date and source, as history in the past
  tense; the scenario-check test's docstring, the "routine branch no longer masks" sentence, the
  ceiling-bypass list ("(since removed)"), the `terrain_c_routine` sentence ("a local since
  removed") and the rise-ahead test's note. In `flight_control.lua`: the `dbg_terrain_routine_binding`
  comment has its dated source back ("regression test 2026-11-29, defect 1") with the supersession
  marked.
  - **Names kept.** The brief said comments and docstrings only, so the class and
    `test_a_continuous_shallow_upslope_keeps_the_routine_branch_engaged` keep their names; each
    docstring says so. A rename is still open.
  - **Rise-ahead test: the 90 m line holds now, not asserted.** Lowest over the rise 96.65 m
    (highest 118.84), the same with the 10 % rule off. Recorded in the docstring; adding the
    assertion was outside "docstrings only".
- **Fix 3, three guard tests** (s14 module):
  - (a) `test_u48_the_dip_is_held_to_a_tenth_of_the_floor`: 44.9 m, sinking 0.5 m/s, profile
    values 0.5, 0.12 and 0.1 all bind (line 45 m).
  - (b) `test_the_follower_adds_nothing_across_a_terrain_bind_and_release`, the terrain twin of
    the floor test. The ridge stands 150 m off the track, so ground avoidance binds (30 steps) but
    `w_tf` (U49, track only) stays 0. With the ridge on the track, ground avoidance did not bind
    (measured: 0 binds; see Notable Discoveries), and `w_tf` moving `w_ref` would confound the
    follower's net anyway. The test also asserts floor protection and `w_tf` stay off.
  - (c) `test_a_failed_asl_read_gives_no_early_climb` (one `law_update`, `w_tf` 0.0667 valid vs 0
    invalid) and `test_the_look_ahead_switch_turns_the_rise_off` (helper 5.0 vs 0).
- **Fix 4.** `test_a_non_finite_ground_or_height_gives_no_rise_under_puc_lua`, seven cases
  (NaN/inf ground, NaN/-inf height in either row, NaN distance, NaN lateral), run with
  `_EXEC_TOOLS` monkeypatched to `("lua5.1", "lua5.5")`, skipped when neither is on PATH. Here
  lua5.5 runs them.
  - **Took the NaN-safe return** (`rise > 0.0 and rise or 0.0`). Bit-exact: every digest test
    (all live in `test_flight_control_law.py` and the s14 module) passes unchanged, and so does
    the full suite. The only finite input where the two forms differ is a rise of exactly
    `-0.0`: `math.max` keeps the sign, the new form gives `+0.0`. `w_tf ~= 0.0` treats both as
    zero and no digest prints `w_tf`; the trace line would print `0` instead of `-0`.
- **Optional 1.** `test_ten_minutes_at_the_floor_do_not_sag` asserts ≤ 60 rising edges again
  (measured 37).
- **Optional 2.** `test_out_of_power_the_balance_counts_the_ground_rise_as_climb_wanted`: one
  step at the goal height, collective on the stop, level, over a 5 % rise with `w_tf` 2: share
  0.48; over flat ground 1.0. A closed-loop version was tried first and dropped: in the toy plant
  the mutant moved the mean share by about 0.01-0.03 and the lowest height by 0-6 m, too fragile
  to bound.
- **Optional 3: a comment, not a pin.** The digest comment says the 4 s window is part of both
  recorded profiles, that both recordings include `w_tf` on purpose (it is these scenarios'
  coverage of `w_tf` over relief), and that a `w_tf` change also fails the item 6, U38 and U48
  off-value tests for a reason that is not their own switch. Pinning the window to 0 in the
  drivers would re-record both and drop that coverage; pinning it to 4.0 changes nothing that
  matters, because the misleading failure comes from a `w_tf` code change, not from `_PROFILE`.

### Mutation checks (each applied in place, run, restored and checked by sha256)

| guard | mutant | result |
|---|---|---|
| fix 3 (a) U48 hold | `0.1` → `1.0` | new test red: `['false', 'false', 'true']`; the existing off-value test stays green, as the review found |
| fix 3 (b) re-base | `vff_rebase = floor_binding` | terrain twin red: net −0.0267 on the first step after |
| fix 3 (c) ASL gate | `and measured.asl_valid ~= false` deleted | red: `w_tf` 0.0667 with ASL invalid |
| fix 3 (c) helper switch | `not profile.terrain_lookahead_enabled` deleted | red: 5.0 |
| optional 2 | `w_target = w_target + w_tf` deleted | red: share 1.0 |
| fix 4 | ground guard and height check deleted, `math.max` return | 4 PUC cases red (NaN ground, NaN height in each row, -inf height); every LuaJIT case green |
| fix 4 | guards deleted, NaN-safe return kept | green: the return alone holds them; the guards are now a second layer |
| optional 1 + fix 1 | `vff_rebase = false` (item 2 (a) off) | ten-minute test red (47.89 m; 104 edges, past the 60 bound on its own); the strict xfail XPASSes, so it fails |
| docstring claim (fix 2) | ceiling bounds the whole `w_ref`, `w_tf` added back | `TestRoutineTerrainBinding…` red, as the new docstring says. The other form (ceiling on the whole `w_ref`, no add-back) keeps that class green; across the whole suite only the item 6/U38 off-value digest test catches it. So the docstring names only the first form. |
| digest comment claim | `w_tf_target = 0.0` | item 6 and U38 digests both change; U48's off-value test fails too |

### Files Changed
- `aircraft-layer/dcs-export/Petrobrain/flight_control.lua`: the dated `dbg_terrain_routine_binding`
  comment restored with its supersession; the helper's NaN-safe last line, with a one-line why.
- `aircraft-layer/tests/test_flight_control_law.py`: fix 2 prose; the digest comment (optional 3).
- `aircraft-layer/tests/test_flight_control_law_s14_2026_12_01.py`: the new tests above; the
  edge bound.

### Checks (aircraft-layer)
- ruff format --check: pass. ruff check: pass. mypy src (strict, from inside): pass.
- `luac5.1 -p` on every `dcs-export` Lua file: pass. `GETGLOBAL` set of `flight_control.lua`:
  identical to `c04d67b9`.
- `fast-tests.sh aircraft-layer`: 1586 passed, 1 xfailed.
- Full suite (`fast-tests.sh --full aircraft-layer`): **1687 passed, 1 xfailed**. That is 1674
  plus 13 new passes (gust high side −3, terrain twin, 7 PUC cases, helper switch, ASL gate,
  balance, U48 hold), plus the 1 new strict xfail.

### Notable Discoveries
- **A ridge on the track did not bind ground avoidance in this frozen-aircraft step test**
  (measured: 0 binds, while `w_tf` reached 2 m/s). My unverified reading: `w_tf`'s climb already
  puts `a_ref_final` at or above the trigger's capped terrain demand, so the strict `>` does not
  fire. A terrain-binding test therefore needs the ridge off the track. Worth a look at whether
  a real ridge on the track can ever bind while `w_tf` is climbing.
- **The review's "ceiling on the whole `w_ref`" mutant comes in two forms** (above). Only the
  add-back form has a direct test; the other is caught only by the off-value digests, with a
  misleading message.

## Terrain trigger amendment

Petrobrain is a hobby add-on for the DCS World video game; this is the simulated Mi-24P's mode 1
law. Base `9c7f8769`. Spec: `plan.md`, "Amendment: terrain trigger against the early climb
(2026-12-01)", plus the brief's two additions from `alignment.md`, "Plan check — terrain trigger
amendment", finding 1.

### Implementation Summary

**Stopped before committing the clause, as the brief requires.** The combined break test (item 3's
held-open window, U50, plus a ridge that needs a climb on roll-out, 50 m floor) tripped both stop
conditions. No law or test code is committed. This section records the measurements.

All numbers are from the toy plant (`_S12_PLANT_LUA`, shipped profile). The law with the clause is
the designer's variant D (`tfix_D`, the plan's exact clause). The law without it is `tfix_tip`;
both are byte-identical to `9c7f8769` apart from the one added line.

### Scenario

- 180° break (`heading_deg = 180`, `turn_rate_deg_s = 40`) from 120 m AGL at 217 km/h, take
  collective 0.25.
- The bank costs lift: `extra_w = -bs × min(|bank| / break_max_bank_deg, 1)` with bs 6, 9 and
  12 m/s (`_ITEM3_BREAK`'s form).
- The ridge starts at track distance `x0`, rises at `slope` and has a flat top at `height`. The
  plant's track is 1-D, so the turn does not change what lies ahead.
- Grid: the plant's full grid (100–1500 m ahead), or flat until the ridge is 400 m ahead.
- Roll-out is the first step after the first floor bind with `rate_override_deg_s == nil`.
- Reported values:
  - **max20**: the highest AGL in the 20 s after roll-out.
  - **top**: the highest AGL over the ridge's flat top within 30 s of roll-out. Over flat ground
    this equals max20. It is the figure comparable to U50's "+17.5 m over the floor", because the
    ground under the aircraft is level there.
  - **lowest**: the lowest AGL anywhere in the run.

### U50 baseline on this tip, flat ground: the accepted figure does not reproduce

| bank sink | lowest | collective at roll-out | max20 (U50 accepted 67.5) |
|---|---|---|---|
| 6 | 50.00 | 0.76 | 77.13 |
| 9 | 50.01 | 1.00 | 82.15 |
| 12 | 49.63 | 1.00 | 75.25 |

- The clause gives the same digits over flat ground: `w_floor` is nil there, so it is never
  reached.
- A 90° break from 120 m gives 62.4 / 69.5 / 77.2.
- The plan's 67.5 came from the design-stage prototype, before items 1 and 2 were integrated. I
  could not find its driver in the scratchpad. **Even with the clause off, this tip is already
  7.8–14.7 m over the accepted figure** in the 180° shape.

### Combined: bank sink 9 (the plan's item-3 sink), off → on

| ridge (x0 / height / slope) | grid | max20 | top | lowest |
|---|---|---|---|---|
| 1700 / 60 / 0.5 | full | 98.1 → 130.8 | 78.7 → **106.7** | 50.0 → 76.5 |
| 1700 / 100 / 0.5 | full | 98.0 → 138.1 | 81.4 → **136.7** | **34.7** → 64.3 |
| 1700 / 100 / 0.7 | full | 98.0 → 153.9 | 77.1 → **154.8** | **23.8** → 63.3 |
| 1900 / 100 / 0.5 | full | 133.1 → 140.6 | 80.8 → **120.7** | 50.0 → 56.6 |
| 2100 / 100 / 0.5 | full | 138.2 → 143.3 | 79.6 → **115.3** | 50.0 → 52.8 |
| 2500 / 60 / 0.5 | full | 109.8 → 109.9 | 51.1 → 60.3 | 47.5 → 50.0 |
| 2500 / 100 / 0.7 | full | 145.8 → 148.6 | 56.6 → 56.7 | 50.0 → **48.9** |
| 1700 / 60 / 0.5 | 400 m | 98.1 → 105.6 | 78.7 → **105.6** | 50.0 → 50.0 |
| 1700 / 100 / 0.5 | 400 m | 98.0 → 67.0 | 81.4 → 67.0 | **34.7** → 38.1 |
| 1700 / 100 / 0.7 | 400 m | 98.0 → 70.6 | 77.1 → 70.6 | **23.8** → 28.5 |
| 2500 / 100 / 0.7 | 400 m | 115.3 → 115.3 | 82.1 → 85.7 | 42.16 → **42.14** |

Across bank sinks 6, 9 and 12 (4 ridge positions × 4 shapes × 2 grids, 96 runs each way):

- **Highest point.** With the clause on, `top` reaches 155 m over a 100 m ridge top (full grid,
  bs 9), i.e. +105 m over the floor, against the accepted +17.5. max20 reaches 175 m.
- **Lowest AGL.** The clause is far better wherever the ridge was locked out before. At bank
  sink 12, x0 1700, ridge 100 m, slope 0.7, the lowest goes from −21.1 m (through the ground) to
  +18.1 m on the full grid, and to 6.0 m with the 400 m reveal. It is slightly worse in four runs:
  - full grid, bs 9, 2500/100/0.7: 50.01 → 48.87;
  - 400 m reveal, bs 6, 2100/100/0.5: 48.86 → 48.77;
  - 400 m reveal, bs 9, 2100/100/0.7: 49.87 → 49.71;
  - 400 m reveal, bs 9, 2500/100/0.7: 42.16 → 42.14.

### The mechanism (one traced run: bs 9, x0 1700, 100 m, slope 0.5, full grid)

- **Off.** Terrain protection stays locked out through the whole break, although `w_floor` climbs
  from 0.4 to 13 m/s above a `w_ref` of 4. This is the amendment's lockout, here behind the break's
  own demand. The aircraft sinks to the 50 m floor, rolls out at 70 m, and the goal re-pins to 70
  (`law_update`, "Decision 29 REVISED"). Protection binds only after roll-out, at 12 m/s, and he
  crosses the crest at 40 m AGL (lowest 34.7).
- **On.** Terrain protection binds at t = 5 s inside the break, at 89 m, and arrests the sink at
  77 m. Floor protection never binds. The break's collective stays at 1.00 through the break,
  under the hold and the protective steps, and he climbs 2–3 m/s for 17 s. He rolls out at 123.7 m,
  and **the goal re-pins to 123.5 m AGL**. He crosses the crest at 67.6 m, then climbs back to the
  re-pinned 123.5 m AGL over the ridge top (top 136.7).
- So the overshoot is three accepted mechanisms stacking:
  1. the clause lets a real terrain need bind inside the break;
  2. the break holds the raised collective to its end (item 3, U50);
  3. the break's end re-pins the AGL goal to wherever that left him (Decision 29 revised).

  The clause's own demand stays inside its caps. The excess height is the re-pinned goal, held
  over the rest of the route.

### Addition 2 — `w_hi` is finite on every path

`law_routine_rate_band` has one `return`, and `w_hi` is its `climb`:
`law_profile_num(profile.routine_climb_rate_mps, 8.0)`, which is finite or 8.0, then 8.0 again if
it is ≤ 0. `w_hi` is not reassigned between that call (`flight_control.lua:2065`) and the trigger
(`:2251`).

Probed with `routine_climb_rate_mps` ∈ {nil, NaN, +inf, −inf, 0, −3, 8, 1e308}, `h_m` ∈ {60, NaN,
±inf} and `alt_accel_cap` ∈ {1, NaN, +inf}. All 96 combinations return a finite `w_hi`: 8.0
everywhere, except 1e308 for 1e308. No guard is needed.

One correction to the plan's "Non-finite inputs" sentence: NaN makes the new comparison false, as
it says, but ±inf does not. `w_ref = −inf` makes `w_floor > −inf` true. `a_ref_final = +inf` makes
the `min` return `w_hi`, so the clause can still fire. Neither value is reachable from the clamped
paths that build them.

### Not done (stopped)

The clause, its comment, tests 1–4 and the Cause-A comment edit; the mutation checks; the locals
measurement; the suite runs. Nothing in `aircraft-layer/` changed.

### Checks
- aircraft-layer: no source or test change, so no checks were run against a change.

### Notable Discoveries
- **U50's accepted figure (67.5 m after a break near a 50 m floor) does not hold on the current tip
  even without the clause.** The 180° break from 120 m ends its 20 s window at 75–82 m. The user
  accepted 67.5 from a prototype measured before items 1 and 2 were integrated.
- **Clause, break hold and goal re-pin interact.** With the clause, a ridge seen during a break
  near the floor makes terrain protection climb him inside the break. The break end then re-pins
  the AGL goal to that height, up to about 124 m AGL in the traced run. Without the clause, the
  same ridge is crossed at 24–40 m AGL, or flown into at bank sink 12. So the clause fixes a real
  lockout inside breaks, which the amendment did not list among its cases. Its cost here is
  height that the re-pin keeps.

### Built, after U51–U53 (2026-12-01)

Base `d3bc745a`. The user's decisions (plan.md, "Decisions after the combined break test"): keep
the height reached at the break's end (U51), the clause stays on inside breaks, 77–82 m after a
break near a 50 m floor is accepted (U52), the post-gust overshoot stays a strict xfail (U53).

#### Files changed
- `aircraft-layer/dcs-export/Petrobrain/flight_control.lua` — the clause, exactly the plan's (the
  designer's variant D, byte-identical to `tfix_D` apart from comments), its comment, and the
  Cause-A comment now saying a routine demand can no longer hold the trigger off either.
- `aircraft-layer/tests/test_flight_control_law_s14_2026_12_01.py` — tests 1–3 and the combined
  break test (below).
- `aircraft-layer/tests/test_flight_control_law.py` — test 4: the existing flat-ground test's
  docstring gains the plan's lines on which assertion rests on what. No assertion touched.
- `plans/flight-lift-vector/plan.md` — "Non-finite inputs" corrected for ±inf (addition 2 of
  this section).

#### Tests added (measured with the clause / without it)
- `test_a_ridge_seen_late_gets_protection_while_the_early_climb_slews` (test 1) — unmet steps 0
  / 131; `w_tf` rising on 133 steps after the reveal; `w_ref` 1 s and 2 s after the reveal 5.17
  and 10.17 / 1.55 and 3.25; lowest 23.89 / 18.62. Bounds as the plan: 0, ≥ 100, ≥ 4, ≥ 9, ≥ 22.
- `test_a_commanded_climb_toward_a_ridge_gets_protection` (test 2) — lowest 68.86 / 3.70, 2
  protection edges. Bounds ≥ 50 and ≤ 10.
- `test_shipped_profile_flat_ground_with_a_sink_gives_no_terrain_demand` (test 3) — relief 0.5
  and 4.9 m, sinks 3, 5, 8 m/s: `w_floor` nil and no bind in all six.
- `test_a_break_near_the_floor_over_flat_ground_ends_inside_u52[6, 9, 12]` — the combined
  driver over flat ground: highest in the 20 s after roll-out 77.13 / 82.15 / 75.25 (identical
  without the clause). Bound 85 m, lowest ≥ 49 m (measured 50.00 / 50.01 / 49.63). Cites U52.
- `test_a_ridge_on_the_roll_out_of_a_break_near_the_floor[12, 9]` — ridge from x = 1700 m,
  slope 0.7, 100 m, full grid. Cites U51.

  | bank sink | lowest, without → with | top over the ridge, without → with | bounds |
  |---|---|---|---|
  | 12 (the worst case) | **−21.05 → 18.07** | 41.85 → 77.83 | lowest ≥ 15, top ≤ 81 |
  | 9 (item 3's sink) | 23.80 → 63.34 | 77.10 → 154.76 | lowest ≥ 60, top ≤ 158 |

  The 12 m/s row is the clause's gain: through the ground without it, 18 m clear with it.

#### Mutations (each restored by checksum, `9a181f01…` before and after)
| mutation | red |
|---|---|
| clause deleted | test 1 (131 unmet), test 2 (lowest 3.70), both combined-ridge cases (−21.05, 23.80) |
| `w_floor > 0` deleted | the existing flat-ground test (`terrain_binding` true) |
| `w_hi` deleted | test 2: **52 edges**. The plan says 74; 74 is not what the plan's clause minus `w_hi` measures here, so the test docstring and the Lua comment cite 52 |

#### The plan's table, re-measured on the built law
`tfix_tools/probe.py`, sets `late`, `late_speeds`, `climb`, `descent`, `straight`, `bump`: every
line byte-identical to `tfix_D`. Each row of the plan's "design" column reproduces: 23.9 / 0 / 2,
10.9 / 0 / 2, 1.5 / 0 / 2, 46.7 / 0 / 2, 59.9 / 0 / 4, 56.0 / 0 / 2, −6.7 / 0 / 2, 42.4 / 0 / 2,
83.1 / 0 / 6, 68.9 / 0 / 2, 67.7 / 0 / 2, 91.3 / 0 / 6; straight grid 0 locked; the 6 m bump 0
locked.

#### Checks
- aircraft-layer `ruff format --check` and `ruff check` (src, tests): pass. `mypy src`: pass.
- `luac5.1 -p` over `dcs-export/*.lua` and `dcs-export/Petrobrain/*.lua`: pass.
- Locals (`luac5.1 -l -l`): main chunk 169, `law_altitude_shaper` 73, `law_update` 145, all as
  the tip. The `GETGLOBAL` list is identical to the tip's.
- `fast-tests.sh aircraft-layer`: 1594 passed, 1 xfailed. `--full`: **1695 passed, 1 xfailed**
  (1687 + 8 new). Every off-value digest and the BL-B147 golden pass unedited, so they are
  bit-exact.

#### Notable
- **The clause chatters in some combined break cases.** With the clause on, the 30 m / slope 0.3
  ridge at x0 1700 gives 46 protection edges at bank sink 9 and 54 at 12 (0 and 2 without it);
  the 60 m and 100 m ridges at the same x0 give 10–36 (`cb/combined2.py`, full grid). Test 2's edge bound covers the commanded climb only. Not
  sized further; it is protection inside its own caps, toggling, and a flight would show whether
  it is felt.

### Pre-DoD fix: finite estimator reads (Q-b)

Source: `review-2026-12-01-u42-u44.md`, Q-b. Base `b370c12d`. Petrobrain is a hobby add-on for the
DCS World video game; this is the simulated Mi-24P.

#### Built
`read_estimator_raw` (`flight_control.lua`) now gates every read on `law_is_finite` where it had a
type check. A non-finite value takes the path a non-number already took; finite reads are
unchanged.

| read | non-finite → |
|---|---|
| `Position` x/y/z (all three) | `pos_valid = false`, the existing no-information path |
| `Heading` | `psi_deg` 0.0 |
| pitch, bank (`LoGetADIPitchBankYaw`) | 0.0 each |
| angular velocity x/z/y | 0.0 per component |
| `LoGetVectorVelocity` x/y/z | `vec_*` stay nil (no vector this step) |
| slip ball | nil (the NaN check now covers ±inf too) |

**One departure from the letter of the brief: the vector read is all three or none**, not per
component. `est_sample` takes the vector once `vec_n` is set and pushes `vec_u`/`vec_e` into
ring sums: a nil there raises (`ring.sum_v + value`), and a NaN stays in the sum until the
estimator next resets (`est_ring_rebase` does not recompute `sum_v`). Per component, a NaN
`vy` would have become that raise. The partial case was already a raise for a non-number
component; it now takes the no-vector path. Position was already all-or-none.

**Not guarded, deliberately:** the trace-only reads further down (`LoGetAccelerationUnits`,
`LoGetAngleOfAttack`, `LoGetAngleOfSideSlip`, the six RPM args). They have no type check today,
feed only `tostring` in the trace line and close no loop; a NaN there is information in a log.

Main-chunk locals 169 → 169 (`luac5.1 -l -l`); `GETGLOBAL` list identical (39 names).

#### Tests
`test_the_take_survives_a_non_finite_estimator_read`, 13 reads × {NaN, +inf, −inf} = 39 cases
(`test_flight_control_law_review_2026_12_01.py`). R2's recovery shape: 1.64 s of the bad read
(past U44's 1.0 s), restore, nose up 11° at frame 100; asserts the take stays active, no axis
departs more than 0.1 from its pre-window write during the bad window (guarded worst 0.035, pitch
trim drift), and the pitch stick moves > 0.1 afterwards (guarded least 0.644). `_EST_READ_PATCH`
shadows the getters inside `read_estimator_raw` only, because `read_measured` reads the same mocks
with its own guards (a NaN bank there releases the envelope "nan" before the estimator matters).
Vector cases run with `velocity_source = "vector"`, the rest with the harness's "position".

**Mutation, per guard, against patched text (never the working file):** each guard reverted alone
to its old type check. 38 of 39 red. Released on `output_hold` with the stick frozen in every case
but two kinds: a ±inf roll rate is never held — it reaches the roll stick clamped, hard over
(±1.0) for the whole window, caught by the swing assertion; and a NaN ball under the reverted
guard is green, correctly, because the old check already covered NaN (its ±inf cases are red).

#### Checks
- `ruff format --check src tests`, `ruff check src tests`: pass. (`ruff … .` over the whole
  subproject flags `research/2026-10-06-unit-id-join-reduce.py`, untouched, pre-existing.)
- `mypy src`: pass. `luac5.1 -p flight_control.lua`: pass.
- `fast-tests.sh aircraft-layer`: 1633 passed, 1 xfailed. The six `test_flight_control_*` files
  in full: 687 passed, 1 xfailed.

#### Notable
- **A stale premise in an existing test, not edited** (no permission to change existing tests):
  `test_the_pitch_axis_answers_again_after_a_nan_pitch_read`'s docstring says *"0.8 s, not 1 s:
  the estimator's own pitch read has no finite check"*. That is no longer true; the 0.8 s window
  is still valid, only its stated reason has gone.
- **Before this fix, a ±inf body roll rate put the roll stick hard over without releasing the
  take** — finite after a clamp, so neither the output hold nor U44 saw it. Measured in the toy
  harness only.
