# Implementation — U42, U43, U44 (full law review decisions, 2026-12-01)

Petrobrain is a hobby add-on for the DCS World video game; everything here is the simulated
Mi-24P's mode 1 flight-control law in that game.

Spec: `plan.md`, "## Full law review decisions (2026-12-01)". Base `215fb502` on
`feature/bl16-lift-vector-law`. One commit per item.

### Implementation Summary

| item | commit | what changed |
|---|---|---|
| U42 | `89e6e612` | pedal-ceiling collective ease only below `pedal_recovery_speed_kmh` (60 km/h IAS) |
| U43 | `af680462` | routine sink limit ramps 4 → 8 m/s between 50 and 80 km/h IAS |
| U44 | `cda44120` | an axis held for a non-finite target for over 1 s releases the take, cause `output_hold` |

## U42 — pedal ease at slow speed only

**Change.** The ease (`pedal_binding`, in `law_altitude_shaper`) now also needs
`pedal_low_speed_regime`. That flag (`law_pedal_margin`) is now
`law_is_finite(ias_kmh) and ias_kmh < pedal_recovery_speed_kmh`. A non-finite IAS is therefore
not slow speed. Before, NaN and +inf already read as "not slow" (comparison false), but -inf read
as slow. Every consumer of the flag takes something away: the ease, the climb scale and the
`h_ref` follow. Without a speed there is no proven slow-flight need, so none of them should act
("a need must be real"). In flight, `read_measured` already turns a bad IAS into 0 and the
envelope check releases the take, so this only matters for a direct `law_update` caller.

**`t_y` clamp at the believed ceiling: left at all speeds, unchanged.** After the 1a fix, the
belief moves only when there is evidence of a pin: the law asked for more pedal than it got, by
more than `write_bias_settle_band`. So at cruise the clamp bounds the integrator only at a stop
the pedal has shown it cannot pass, and right pedal it could really reach is not taken away.
**What would make that false:** a belief learnt low by a genuine but brief pin at slow speed,
carried into cruise. The belief is not re-learnt upward while the clamp holds `t_y` at it (the
intent never exceeds the measured pedal, so there is no shortfall), so it would last for the
session. I did not change it, because that needs a decision on how the belief is allowed to go
back up, and that is beyond U42.

**Tests.**
- `TestPedalEaseSpeedGate` (new, `test_flight_control_law.py`): at 60, 144 and 250 km/h, a pedal
  at the believed stop (0.65 against 0.678) gives exactly the same `w_ref` as no pedal demand,
  and `pedal_binding` is false. At 59 km/h it binds and `w_ref` is lower. A NaN, +inf or -inf
  IAS does not bind.
- `test_a_low_believed_pedal_ceiling_does_not_stop_a_descent_being_arrested_at_250`: the
  non-strict xfail is removed, so it is now a plain test.
- **Existing tests moved, with the plan's change as the reason:** `TestPedalCeilingEase`'s six
  scenarios now fly at 40 km/h (`_EASE_IAS_KMH`). They used `_measured`'s default of 144 km/h, so
  after U42 their four "does not bind" assertions would have passed on the speed gate alone,
  which is the silent loss of coverage implementer step 1b warns about. All six pass at
  40 km/h, including the two that assert binding happens.

**Numbers** (review toy plant, descent 500 → 300 m at 250 km/h, 120 s):

| believed ceiling | review (`6dfd8fc6`) | after U42 |
|---|---|---|
| 0.678 | levels at 297.5 m | not re-run |
| 0.40 | 116.8 m, still sinking | min 297.5 m, at 300.0 |
| 0.35 | 49.6 m, floor protection | min 297.5 m, at 300.0 |

**Counterfactuals run** (perturbation on the committed file, restored and checked by `shasum`):
- gate removed (`and pedal_low_speed_regime` → `and true`): 7 red (the 3 non-finite cases, the
  3 cruise cases and the 1b test).
- finite check removed (`pedal_low_speed_regime = true and ...`): only the `-math.huge` case is
  red, as expected.

## U43 — the sink-limit ramp

**Change.** New pure helper `law_routine_sink_cap(ias_kmh, desc, limits, profile)`. Between
`limits.vrs_ias_threshold_kmh` (50) and `profile.routine_descent_full_ias_kmh` (80) it ramps
linearly from `limits.vrs_max_descent_mps` (4) to the routine target `desc` (8). Below 50 it
returns `desc`, so the VRS block rules there, unchanged as the spec asks. In
`law_altitude_shaper` the result:
- bounds the band's `w_lo`, so the band's own clamp sets `a_ref_final` to the reference's real
  acceleration, the same as at the band edge;
- replaces `routine_desc` as the sink wall's limit (`sink_limit`).

The wall therefore sits 2 m/s past the ramped limit and stays continuous across 50 km/h
(6 m/s on both sides).

A non-finite IAS gives the ramp's tight end, `min(desc, vrs)` = 4 m/s. Only the routine limit
takes that; the VRS block's own NaN posture (no cap) is unchanged.

**Profile constant.** `routine_descent_full_ias_kmh = 80.0` in `flight_profile.lua`. Source:
the user's sortie-8 line, *"80 km/h is not hover speed, not vortex ring territory yet either"*,
and U43's *"ramp, please"*. It is switched off when set at or below the VRS threshold, which
restores the old step. Both hand profile mocks (`test_flight_control_law.py` `_PROFILE`,
`test_flight_control_lua.py` `flight_profile.ACTIVE`) carry 0.0, the off value, so the
existing scenarios are unaffected. The stale "at every speed" comment on
`routine_descent_rate_mps` was rewritten.

**Cross-key couplings (not guarded beyond what is stated):**
- `routine_descent_full_ias_kmh` must be above `limits.vrs_ias_threshold_kmh`, which comes from
  the lease with a range of 0–200. If the lease sends a threshold of 80 or more, the ramp
  switches itself off and the 50 km/h step returns at the new threshold.
- If `vrs_max_descent_mps` is above `routine_descent_rate_mps`, the helper returns `desc` (a
  flat limit, never above the routine target).

**Tests** (`TestRoutineSinkRamp`, shipped profile):
- the helper gives 4, 5, 6, 7, 8 and 8 m/s at 50, 57.5, 65, 72.5, 80 and 200 km/h;
- 8 at 49.9 (left to the VRS block);
- 4 for a NaN, +inf or -inf IAS;
- the off value gives 8 at 65.
- In the law, one routine step from `w_ref = -20` reaches -4.000 at 49.9 km/h and -4.013 at
  50.1 (no step), -6 at 65, and -8 at 80 and 150.
- Sink wall: 1.0 m/s² for a 9 m/s sink at 65 km/h, 0 at 100; 1.5 at 49.9 and 1.487 at 50.1 for a
  7.5 m/s sink (kept below the wall's own 0.3 g bound, which a 9 m/s sink at 50 reaches).

**Counterfactuals run:**
- ramp off in the shipped profile: 9 red;
- call site unwired (`w_lo` not bounded): the 2 law-level tests red;
- wall limit unramped (`sink_limit = routine_desc`): the wall test red.

## U44 — a held output releases the take

**Change.**
- `write_outputs` keeps `fc_output_hold_s[axis]`, the seconds that axis's target has been
  non-finite in a row. It counts only on live frames (`dt` given); a finite target resets it.
  Paused and take frames leave it alone.
- `output_hold_axis(profile)` returns the first axis past `output_hold_release_s`.
- After the two `dt` writes in `run_active_frame` (estimator not primed, and the ordinary
  path), a returned axis releases the take through `release_take("output_hold")`.
- `release_take` is the envelope release block made into a function and shared with that check;
  it also clears the counters. The counters are reset at every take frame.
- `flight_desired.lua`'s `derive_cause` now passes `output_hold` through as `fd_mode_cause`
  instead of the silent `release`. Body-layer's `decide_flight_speech` therefore speaks the
  urgent "You have controls!", as for `nan`/`dead`, with no body-layer change. The cause is
  also on the status line as `fc_release_reason: "output_hold"`. Which axis held is not reported
  anywhere.
- All four axes count, including one with its `FC_AXES_ENABLED` flag off. All four are on by
  default.

**Profile constant.** `output_hold_release_s = 1.0` in `flight_profile.lua`. It is stated as a
first cut: no known flight path reaches it, so no flight has set the number. Its comment says
which direction is dangerous: shorter releases on a glitch, longer flies a frozen axis.

**Tests.**
- `test_an_axis_held_for_a_non_finite_target_releases_the_take_within_about_a_second`: the
  pitch target is forced to NaN from frame 10 (frames 0.04 s apart). The take is released on
  frame 35, the 26th held frame, 1.04 s in. The test accepts frames 35–37. The release reason
  is `output_hold`.
- `test_a_single_bad_frame_does_not_release_the_take`.
- `test_a_hold_broken_by_one_good_frame_starts_counting_again`: 0.8 s held, one good frame,
  0.8 s held → still active.
- `test_m1_to_off_on_a_held_output_reports_the_cause` (`test_flight_desired_lua.py`).

**Counterfactuals run:**
- release never fires: the release test is red;
- no reset on a finite target: the broken-hold test is red;
- cause not mapped in `derive_cause`: the `fd_mode_cause` test is red.

**Two existing tests changed. Both are U44 consequences and were measured, not guessed:**

1. `test_the_pitch_axis_answers_again_after_a_nan_pitch_read`: the NaN window is now 0.8 s
   (frames 26–45), not 1 s.
   - With `read_measured`'s pitch guard intact, the roll target is still non-finite for exactly
     as long as the bad read. The cause is the estimator's own pitch read
     (`read_estimator_raw`, a type-only check): giving that line `law_is_finite` removed the
     hold (roll held 1.0 s → none).
   - A 1.0 s window accumulates to just over 1.0 and U44 released.
   - Still red with the pitch guard reverted.
2. `test_heading_comes_back_in_band_after_a_nan_heading_read_at_take`: the driver now wraps
   `LoGetSelfData` so the mock moves its position along a finite heading, while `Heading`
   itself still reads NaN.
   - The mock integrates `Position` along `heading_rad`, so one NaN heading made the mock
     position NaN for the rest of the run.
   - This file's profile flies `velocity_source = "position"`, so `v_g`, `a_f` and `a_r` were
     NaN all run, and pitch, roll and collective were held for 7.9 s of the 8 s run.
   - The test passed only because the output hold masked this, and U44 then released on it.
   - The docstring's old claim that a take-frame-only NaN "isolates `read_measured`'s own guard
     from that confound" was false, and is replaced with the measured mechanism.
   - Measured: with the mock fixed there are no holds at all. With the heading guard reverted,
     `fc_in_band_heading` is false and the pedals are held (red, and since U44 also released).

**Side effect worth knowing:** `test_a_non_finite_read_never_reaches_an_axis[pitch NaN]`
(memory `feedback_output_hold_masks_read_guard_tests`: it used to pass with its guard
reverted) now goes red when the pitch guard is reverted, because U44 releases and the test
asserts "active". U44 removes part of the masking that memory describes.

## Files Changed

- `aircraft-layer/dcs-export/Petrobrain/flight_control.lua`: U42 gate and finite flag; U43
  `law_routine_sink_cap` (exported as `M.law_routine_sink_cap`) and its two uses; U44
  `fc_output_hold_s`, hold counting in `write_outputs`, `output_hold_axis`, `release_take`
  (envelope release now uses it), the two checks, and the reset at each take.
- `aircraft-layer/dcs-export/Petrobrain/flight_profile.lua`: `routine_descent_full_ias_kmh`,
  `output_hold_release_s`; the `routine_descent_rate_mps` comment updated.
- `aircraft-layer/dcs-export/Petrobrain/flight_desired.lua`: `output_hold` cause.
- `aircraft-layer/tests/test_flight_control_law.py`: `TestPedalEaseSpeedGate`,
  `TestRoutineSinkRamp`, `_EASE_IAS_KMH` (ease scenarios moved to 40 km/h), `_PROFILE` field.
- `aircraft-layer/tests/test_flight_control_law_review_2026_12_01.py`: 1b now a plain test; the
  pitch and heading guard tests changed as above; three U44 tests.
- `aircraft-layer/tests/test_flight_control_lua.py`: two mock profile fields.
- `aircraft-layer/tests/test_flight_desired_lua.py`: the cause test.

## Checks (aircraft-layer)

- `ruff format --check`, `ruff check` (src, tests): pass.
- `mypy src`: pass.
- `luac5.1 -p` on every `dcs-export` Lua file: pass. `flight_control.lua`'s `GETGLOBAL` list is
  identical to the base's.
- `pytest tests -q -n auto`, after each item:
  - base: 1577 passed, 2 xfailed;
  - U42: 1585 passed, 1 xfailed;
  - U43: 1601 passed, 1 xfailed;
  - U44: 1605 passed, 1 xfailed.
  - The remaining xfail is finding 2 (strict).
- Golden (BL-B147) and off-switch digests: **none changed**, and none were re-recorded. The
  golden flies the hand profile, where the ramp is off, and no golden or off-switch scenario
  binds the pedal or holds an output.
- Lua locals (`luac5.1 -l -l`), base → now:

  | function | base | now |
  |---|---|---|
  | `law_update` | 141 (23 upvalues) | 141 (23 upvalues) |
  | `law_altitude_shaper` | 67 / 8 | 68 / 9 |
  | `law_pedal_margin` | 12 | 12 |
  | `law_routine_rate_band` | 9 | 9 |
  | `law_routine_sink_cap` | — | 8 / 3 (new) |
  | `write_outputs` | 15 / 8 | 16 / 9 |
  | `output_hold_axis` | — | 7 / 2 (new) |
  | `release_take` | — | 1 / 9 (new) |
  | `run_active_frame` | 28 / 38 | 28 / 38 |
  | **main chunk** | 164 | **168 of Lua 5.1's 200** |

## Notable Discoveries

- **The estimator's raw reads (`read_estimator_raw`) check type only, not finiteness. This is
  an open finding, not fixed here.**
  - Measured: a NaN pitch read holds the roll target non-finite for as long as the read lasts.
    Before U44 that was silent; now a sustained one over 1 s releases the take with "You have
    controls!".
  - Its position-source path keeps a NaN sample in its incremental sums for the rest of the
    run (measured through the test mock, with `velocity_source = "position"`).
  - The shipped `"vector"` path was not measured.
  - Candidate for the next fix round: the same `law_is_finite` treatment finding 7 gave
    `read_measured`.
- **The test mock's `LoGetSelfData` moves `Position` along `heading_rad`, so any test that sets
  a non-finite heading also poisons the position for the rest of that run.** Any future guard
  test that drives `heading_rad` non-finite needs the wrapper the heading test now uses.
- **The main chunk of `flight_control.lua` is at 168 of 200 locals.** The `law_update` split
  moved the pressure from the function to the file.
- Comments: one stale line rewritten (`routine_descent_rate_mps`, "at every speed"). One false
  isolation claim replaced in the heading guard test's docstring. The envelope block's inline
  body replaced by `release_take`. No dated lines or user quotes removed.
- Behaviour-affecting constants: both new ones are `flight_profile.lua` fields, aircraft-layer's
  own per-aircraft mechanism. The body-layer tuning loader does not apply here.
