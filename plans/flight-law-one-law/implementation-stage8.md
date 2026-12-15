# BL-B154 Stage 8 (amendment 17): removal of today's flight law -- implementation

DCS World video game add-on; the simulated Mi-24P. Built from `plans/flight-law-one-law/plan.md`
section 1.28, all of it, in the build order of 1.28 (5), with the user's answers of 2026-12-15
(U115: no card 14; U116: remove the three body-layer values; U117: the stage switches stay, `slow`
goes, `[[BL-B162]]`; U118: Diagrams 23 to 25 approved). Branch `feature/bl-b154-one-law`, base
`e167bb94`.

### Implementation Summary

The one law flies every take. Today's law (30 functions), its seam (`law_call`, the flag file,
`fc_law_kind`), `min_take_ias_kmh`, the `slow` switch, the collective-step calibration aid, 88
profile values, three limits (U116) and 55 trace fields are gone. A take with no law to fly is
refused through `check_unpark_preconditions` with `fc_refuse_cause` `"no_law"`. The bench gate held
bit for bit through every commit.

## The bench gate

`aircraft-layer/tests/test_flight_control_one_law_gate.py`, commit 1: the SHA-256 of every control
the one law writes through the whole `flight_control.lua` frame loop (the harness's `_run`), with
the real `flight_law_one.lua`, the shipped profile and the estimator's signal mocks: a take at 200
km/h with a height (350 m), a speed (220 km/h) and a heading (30°) change; a break to 270° that rolls
out; a pilot release, a take at 0 km/h and a hover turn; a hand-back by the nose (31°) and a second
take at 150 km/h with a height change. 3000 frames, 2791 with writes, 1331 distinct.

| | digest |
|---|---|
| commit 1 (`e167bb94` + the test; flag patch and `min_take_ias_kmh` 0) | `c6235e592ddeb75c7e487466bcc1bafaff959d5815bc7359c44516b8d24ba2c7` |
| commits 2 to 11 (from commit 4 without the patch and the key) | the same, every commit (the test is in every full run below) |

Checked at commit 1: every phase is flown by the one law (`fc_law_kind` `one` at A, B, C, D2; `nil`
after the nose hand-back), the trace built and discarded changes no write, and the counterfactual
(`one_law.t_stop_s` x 1.1) gives another digest. Without the flag patch (today's law) the same
scenario gives `56b4a62f...` and does not hand back on the nose.

Commit 8 adds to the gate file the test 1.28 (8) asks for: every `profile.NAME` the one law's code
reads is a finite number in the shipped profile. Shown red by renaming `routine_climb_rate_mps` in
the profile (restored by content; the profile diff after was the commit's own).

## Locals (`luac5.1 -p -l -l`, the `locals (N)` line)

| | main chunk | largest function |
|---|---|---|
| `e167bb94` | 182 | `law_update` 142 locals; `run_active_frame` 37 locals, 44 upvalues |
| after commit 4 | 180 (-2: `law_call`, `ONE_LAW_ARMED`) | |
| after commit 6 | 135 (-45: 30 functions + the aid's flag read, 3 locals + its 8 constants + 4 constants only today's law read) | `run_active_frame` 37 locals, 38 upvalues |
| after commit 7 (final) | 134 (-1: `fc_law_kind`) | `flight_law_one.lua` 1213-1265: 60 locals |

The plan reckoned about 146 and counted `law_update` at 147 (this count reads 142 for the same
function at the base: the plan likely counted params + locals); the largest function left is 60
here, 62 in the plan. Same method as `[[BL-B151]]`'s entries.

## Per commit

1. `8b409e61` -- the gate (above). No product change.
2. `56d36949` -- `tests/test_flight_control_goals.py`: the goal functions on the one law's
   `init_at_take` state (a minimal harness: the whole module loaded, the one law, the shipped
   profile, the toy's limits). The break roll-out file's pure tests re-seated there. Old copies kept.
3. `697b50e3` -- the frame-loop harness (`test_flight_control_lua._PREAMBLE`) loads `flight_signals`
   and `flight_law_one`, unarmed; the module-absent seam case sets the global nil itself.
4. `d2717fea` -- the flip (`flight_control.lua`): flag read, `law_call` and the 100 km/h test go;
   `check_unpark_preconditions` refuses with `"no_law"`; the take debug line loses `one_law_flag=`.
   Tests: see "Deviations" 1 to 3.
5. `a0ccf2cf` -- `min_take_ias_kmh` and `slow`: `M.slow_on` and its 9 uses go (the on form kept),
   `speed_goal_bounded`'s lower bound is 0, `climb_open`'s foot `climb_open_lo_kmh`; the profile, the
   debug key (now refused as unknown, a test says so) and the replay tool (every step with a readable
   speed). Toy suite: only the slow-off cases (test (ce) deleted; (ck), (cl), (db), (dd) and the
   trace test lose their `slow = 0` halves).
6. `e79b2937` -- today's law deleted: 30 functions, the test exports (5 goal exports kept), the
   collective-step aid (flag read, constants, the take's seeding), 4 constants only it read; the four
   test files. 6966 -> 3839 lines at this commit. Comments in `run_active_frame` that named the
   deleted functions now name the one law; the module header says what the file is now.
7. `16f97eca` -- `fc_law_kind` leaves the module (5 resets, the set, 8 readers now unconditional),
   the status line, aircraft-layer's schema, body-layer's `FlightControlState`;
   `decide_pedal_binding_speech` says the one law's line only. Unread status fields
   `fc_terrain_w_floor`, `fc_speed_giving` go.
8. `0a1ff579` -- the profile: 88 top-level values go (see the rule below and Deviation 5).
9. `d7144a6e` -- the trace: 55 fields go (106 -> 51 labels in the frame part); label tests
   rewritten for the line as it is, shown red on the old line.
10. `7e470350` -- U116: `MAX_ACCEL_MPS2`, `ROTOR_RPM_FLOOR_PCT`, `VRS_TIGHT_IAS_KMH` out of
    body-layer and the wire; `defaults.toml` regenerated and read; key-for-key out of `fc_limits`,
    `FC_LIMIT_BOUNDS`, the API server's bounds and the replay tool's limits.
11. this commit -- `flight_test.py` (speed from `m_ias` alone, the sink guard's numbers the tool's own,
    the debug API flag named), `EXPORT_SCRIPT_VERSION` and the collector's expectation to
    `"2026-12-15"`, `aircraft-layer/CLAUDE.md`, the profile header, `[[BL-B154]]`, `[[BL-B151]]`,
    `[[BL-B150]]`, `[[BL-B146]]`, this log.

## Inventory re-run before deleting (1.28 (1))

A script over `flight_control.lua` (callers of each "goes" function outside the "goes" set) and
every other `Petrobrain/` file, the tools and body-layer: no "goes" function has a caller outside
today's law but the seam (`run_active_frame` via `law_call`, and the `M.*` exports); no "stays"
function calls a "goes" one. Other files name them only in comments. Matches 1.28 (1).

## The profile, by the rule

"A value goes when, after the law is deleted, nothing in `Petrobrain/`, `Export.lua`, the tools or
the tests reads it." Counted after commit 6, comments stripped: 154 top-level values; 82 with no
reader at all; 5 read only by tests (two set for today's pedal law in the harness's pedal plants,
`routine_collective_min` by (am), `speed_give_floor_kmh` by (bx) and a debug refusal test, `t_roll`
by name collision with a Lua local) -- these go too; and the top-level `k_ball_pedal`, which the
one law reads from its own `one_law` block (`cfg.k_ball_pedal`), not the top level. 82 + 5 + 1 = 88.
Stay: 66 = 47 the one law reads (`profile.NAME` in its code) + 19 only the frame reads
(`law_hz`, the estimator's windows, `lambda_*`, the write-bias and pedal-stop learners,
`output_hold_release_s`, `terrain_max_age_s`, `break_speed_goal_kmh`, `velocity_source`). `one_law`:
155 -> 153. Total 154 + 155 = 309 -> 66 + 153 = 219.

## The rule count, redone (OL22; the inventory's section 5 groups, 114 rules)

Read from the code after the last commit. "A number" is a value in a table the one law reads (no
logic of its own); "frame" is shared code that is not a flight rule; "one-law mechanism" is a single
mechanism of the one law that took the group's job.

| Group (inventory section 5) | Rules | Still a rule | A number | Frame or one-law mechanism | Dead state | Gone |
|---|---|---|---|---|---|---|
| Limits the law is given | 15 | 0 | 12 (V24, V8, V43, V44, V45, P16, H17, V33, V16, O1, Y8, Y13 as the pedal margin) | 1 (Y9, the stop learner) | 0 | 2 (V26 collective floor, Y11 hover pedal band) |
| Lifecycle | 18 | 0 | 0 | 13 (H4 to H7, O2 to O7, O9, O10, V17 as the one law's hold/follow) | 2 (V20 `climb_commanded`, O11 its in-band clear) | 3 (O8, O12, Y12) |
| Inputs to the required change | 11 | 0 | 0 | 10 (section 3's inputs) | 0 | 1 (V3) |
| The generator's parameters | 14 | 0 | 10 (rows) | 4 (P12, H13, Y1, Y4 as the lambda blend) | 0 | 0 |
| Priority at a stop | 14 | 2 (P5, P6: the speed-up for control, one special case) | 0 | 12 (sharing when short, `n* > n_av`) | 0 | 0 |
| Absorbed by the matrix | 6 | 0 | 0 | 5 (the expectation) | 0 | 1 (V47, the raise lag) |
| Should disappear | 36 | 0 | 2 (V13 floor dip, H14 as `tilt_floor_g`) | 4 (V29 and V30 as the lead bound, Y2 as the ball's load weight, Y7 as an expectation) | 0 | 30 |
| **Total** | **114** | **2** | **24** | **49** | **2** | **37** |

Plus the 280 km/h cap (not one of the 114): a number, `limits.max_ias_kmh`. "Dead state": V20's
`climb_commanded` is set by `law_apply_goal` and cleared by the one law in band, and `terrain_return`
is cleared by `law_apply_goal`; neither is read by anything that moves a control (`terrain_return`
is printed in the trace only). Left in place (the plan renames and removes nothing beyond today's
law); listed for the Reviewer.

## Tests: the sorted table (1.28 (1))

| File | Tests (functions) | Kept | Moved | Rewritten | Deleted |
|---|---|---|---|---|---|
| `test_flight_control_law.py` | 272 | 0 | 11 (RateOverrideClearing 3, BankHoldTake's 3 goal tests, ClimbCommanded 3 as 1 parametrised, LambdaHelper 2) to `test_flight_control_goals.py` | 0 | the rest (today's law on its toy plant, incl. its take-rule tests: the one law's take rule is in its own suite) |
| `..._simple_break_2026_12_03.py` | 17 | 0 | 8 (TestTheThreeGoals but its climb case) | 0 | 9 (flown on today's law) |
| `..._s14_2026_12_01.py` | 41 | 0 | 0 | 0 | 41 (all through today's law's toy, `law._s12_run`) |
| `..._review_2026_12_01.py` | 26 | 0 | 10 to `test_flight_control_frame_guards.py` (see Deviation 2) | 1 of the 10 (non-finite read never reaches an axis: no "stays active") | 16 |
| `test_flight_control_lua.py` | 85 -> 82 | 75 (one, the break-markers test, with its precondition moved) | 0 | 2 direction tests -> 4 on the one law; 6 trace-label tests -> 3 | 2 (the calibration-flag tests) |
| `test_flight_control_one_law_seam.py` | 16 -> 11 | 8 | 0 | 1 (the whole-take test on a fake law, every take the one law's) | 7 (today's-law digests, flag, under-100 and no-block cases); new: 2 no-law refusals |
| `test_flight_control_break_roll_out_2026_12_14.py` | 13 | 10 | 0 | 3 (re-seated on the goals harness; D16-5's flown break now a set end state) | 0 |
| `test_flight_control_link_lost_lua.py` | 6 | 6 | 0 | 6 (the fake law and the today's-law halves out; the real one law flies) | 0 |
| `test_flight_law_one_lua.py` | 256 -> 255 | 247 | 0 | 8: (am), (bx) (the shipped values they compared are gone) and the slow-off halves of (ck) x2, (cl), (db), (dd) and the trace test | 1 ((ce), all slow-off) |
| `test_debug_api_lua.py` | 15 | 13 | 0 | 2 (the key count, 50 -> 49; `min_take_ias_kmh` refused) | 0 |
| body-layer `test_flight_authority.py` | -- | -- | 0 | 1 (the speed-up class without `law_kind`) | 3 (today's law's line and its silence above the hover boundary) |

New: `test_flight_control_one_law_gate.py` (5 functions), `test_flight_control_goals.py` (18
functions, 39 cases; `test_the_state_is_the_one_laws` and `test_turn_rate_at_bank_is_the_coordinated_rate`
are new -- no pure test of `law_turn_rate_at_bank` existed), `test_flight_control_frame_guards.py`
(10 moved functions, 27 cases).

## Deviations from 1.28

1. **The harness's profile mirror is replaced, not extended** (commit 4). The plan says the harness
   "loads `flight_signals` and `flight_law_one`". Loaded on the hand-written mirror of today's
   values, the one law held two axes from the first step and handed back ("output_hold") in every
   scenario. The harness now loads the shipped profile and keeps two values of its own (the pedal
   stop seeds at full travel), and mocks the added signals (load factor, angle of attack, vector
   velocity, rotor and engine args). Under the profile's other velocity source, `"position"`, the
   one law still holds an axis and hands back in this harness (the sideslip input is absent with no
   `LoGetAngleOfSideSlip` mock); not investigated, the shipped source is `"vector"` (Discovery 2).
2. **The review file held 19 frame-loop guard tests of shared code** the plan's table did not count
   (it read the file as today's law and its xfails). Applied the plan's sorting rule one test at a
   time, with a mutation run on the one law (each guard put back to its pre-finding-7 type check):
   `read_measured`'s bank guard (the envelope's release), the estimator's roll- and pitch-rate
   guards (`ang_x`, `ang_z`: reverted, the take is handed back), the RPM reads and the output
   stage's hold and its hand-back still tell their guard apart and moved to
   `test_flight_control_frame_guards.py`. The `read_measured` guards for pitch, heading, TAS, w,
   radar, h, ASL and the three rates, and the estimator's heading, pitch, bank, yaw-rate, ball and
   vector guards, did not: each test passed (or failed) the same with its guard reverted, because
   the one law re-checks every `measured` field with its own `valid()`. Those tests were not moved;
   their guards stay in the code. Measured table:

   | guard (`read_measured`) | test on the one law, guarded | reverted |
   |---|---|---|
   | bank | pass | **red** (moved) |
   | pitch, w, radar | red (the scenario does not move that axis in time under the one law) | red |
   | heading, TAS, h, ASL, p, q, r | pass | pass |

   | guard (estimator, vector source, 3 bad values each) | guarded | reverted |
   |---|---|---|
   | `ang_x`, `ang_z` | active | **off, output_hold** (moved) |
   | heading, pitch, bank, `ang_y`, ball | active | active |
   | vector x, z | off, output_hold | active |
   | vector y | off | off |

   With the vector velocity unreadable for 1.64 s, the one law hands back (it holds the controls
   that need a speed it cannot read); with the guard reverted it does not. That is the one law's
   designed behaviour, not a test to keep as "the take survives".
3. **Direction tests rewritten, not deleted** (`TestCollectiveLawDirection`,
   `TestPitchLawDirection`): the output stage's sign mapping is shared. On the one law: a height
   goal above raises the lever (2087 falls), below lowers it; slowing raises the nose (2001 rises),
   speeding up lowers it. `LAW_DIR.collective` flipped turns the climb case red.
4. **`ias=` stays on the trace line.** 1.28 (2) lists it among the rules-only fields; the one law
   fills it (`measured_ias_kmh`), measured over the gate's scenario. The 55 that go are the fields
   never filled on an active line over that scenario, less the raw reads and the learnt stops.
5. **88 profile values, not 87**: the top-level `k_ball_pedal` (see "The profile"). 66 stay, not 67;
   the split is 47 + 19 (the plan's 48 + 19 counted `k_ball_pedal`).
6. **Moved tests of `law_init_at_take`'s own take rule were deleted, not moved**: they test today's
   law's own `init_at_take`; the one law's take rule (bank held at 5° and up, held heading at
   lambda 0, seeded goals) is its own suite's.
7. **The flight-lift-vector plan's `Decision REVISED` pointers, and the reading of `[[AC-B17]]`,
   `[[AC-B24]]`, `[[BL-B149]]`, `[[BL-B152]]` and `[[BL-B144]]`**, are "at the merge" in 1.28 (7)
   and were not done here. `[[BL-B150]]`'s status line is left for the merge (a note added).

## Notable Discoveries

1. **Dead state after the removal**: `climb_commanded` and `terrain_return` (set by the shared
   `law_apply_goal`) and `measured.collective_enabled` (set by `read_measured`) are read by nothing
   that moves a control. Left in place.
2. **`velocity_source = "position"` does not fly the one law in the harness** (an axis held, hand-back
   after 1 s). The shipped value is `"vector"`; the profile keeps `"position"` selectable.
3. **The one law's vortex-ring bound tapers over 0 to 50 km/h** (`vrs_tight_max_descent_mps` at 0
   to `vrs_max_descent_mps` at `vrs_ias_threshold_kmh`), not the user's 2026-11-29 "4 m/s down to
   25 km/h, 2 m/s between 0-25" that today's law flew. More conservative between 25 and 50 km/h.
   `VRS_TIGHT_MAX_DESCENT_MPS`'s comment now says so; the behaviour is unchanged by this stage.
4. **Most `read_measured` guards are no longer load-bearing for a write** (Deviation 2): they still
   decide what the status line, the envelope check and the terrain projection see.
5. **The body-layer suite has one timing-flaky test under parallel load**
   (`test_mission_reading_client.py::test_request_full_polls_until_done_and_deposits_each_state`):
   failed once in a parallel fast run, passed alone four times; unrelated to this stage.
6. **Cross-key coupling** (body-layer tuning): `VRS_TIGHT_MAX_DESCENT_MPS` (0.5..10) should stay at
   or under `VRS_MAX_DESCENT_MPS` (1..10); neither bound guards it. Pre-existing.

## Checks (after commit 11)

- aircraft-layer: `ruff format --check` pass, `ruff check` pass, `mypy src` pass (32 files),
  `luac5.1 -p` on every `dcs-export` Lua file pass, `fast-tests.sh --full aircraft-layer`: 2107
  passed, 16 xfailed (was 2606 passed, 18 xfailed at commit 4, before the four files went).
- body-layer: `ruff format --check` pass, `ruff check` pass, `mypy src` pass (103 files),
  `fast-tests.sh --full body-layer`: see the hand-off report.

Comment pruning: `flight_control.lua` (module header paragraph; 10 comments in `run_active_frame`
that named the deleted functions; the `fc_law_kind` declaration; the take's seam comment),
`flight_law_one.lua` (module header; the comments of the 9 `slow` sites), `flight_profile.lua`
(header; 4 shared comments where one value of a pair went), `test_flight_control_lua.py` (3
docstrings citing the deleted file), `test_flight_control_estimator.py` (1).
