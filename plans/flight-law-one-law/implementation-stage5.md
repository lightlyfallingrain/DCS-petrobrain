# BL-B154 amendment 16 (Stage 5, breaks): implementation

DCS World video game add-on; the simulated Mi-24P. Built from `plans/flight-law-one-law/plan.md`
section 1.27 (D16-0 to D16-7), the "Amendment 16 answered 2026-12-14" revision of D16-1 by U110,
and `explore-stage5.md`. Branch `feature/bl-b154-one-law`, base `904430275544047ee083ebf578a45e609827f85b`.

## D16-0: the base table (measured, law unchanged)

Flown first, alone, before any code change: `plans/flight-law-one-law/bench/stage5_breaks.lua`
(`luajit plans/flight-law-one-law/bench/stage5_breaks.lua "$PWD"` from the repo root). A 90°
break left and right at 100, 150, 200, 250, 280 km/h from 500 m, and at 150/200 km/h from 60 m:

```
v=100   h=500  dir=left   band_t=12.008  bank35_t= 0.00 bank_max=32.99 h_min=498.78 v=99.4..102.4
v=150   h=500  dir=left   band_t=12.54   bank35_t= 4.29 bank_max=40.42 h_min=497.99 v=149.5..152.4
v=200   h=500  dir=left   band_t=14.288  bank35_t= 7.45 bank_max=40.62 h_min=498.04 v=199.6..202.5
v=250   h=500  dir=left   band_t=16.34   bank35_t=10.03 bank_max=41.13 h_min=498.18 v=249.6..252.0
v=280   h=500  dir=left   band_t=17.67   bank35_t=11.59 bank_max=41.18 h_min=498.31 v=279.5..282.1
v=150   h=60   dir=left   band_t=12.54   bank_max=40.42 h_min= 57.99
v=200   h=60   dir=left   band_t=14.288  bank_max=40.62 h_min= 58.04
```
(right-direction rows are within 0.1-0.4 s / 0.03-0.3 m of the matching left row; full table in
the bench script's own output, left and right, no handback anywhere.)

Matches the plan's reckoning closely (12/14/17 s at 150/200/250 km/h). **One finding against the
plan's own text**: D16-4's bullet "most of that [60 m] dip in today's law was the 150 to 200 km/h
speed-up, 49.15 m with no turn at all" describes *today's law*'s own defect — the **one law**,
run here, shows essentially no dip at all at 60 m (57.99-58.04 m minimum, against the 47.5 m
floor and the 95 m clearance): the one law's height-tracking is already tight enough that the
xfail scenario (47.31 m) does not reproduce on it at all before D16-1 to D16-4 are even built.
This is disclosed, not silently assumed: test (dj) below re-checks it after the full build, and
it still holds.

## D16-1 to D16-6: the law changes

- **D16-6** (`flight_profile.lua`, `debug_api.lua`): `break_clear_agl_m` (100, 50-200),
  `break_loss_max_m` (100, 50-200), `break_arrest_mps2` (1.7, 0.5-3.0), `break_spare` (1, 0-1,
  the bench switch) -- all four in-flight keys. Plus `lift_short_test` (0, 0-0.4), a fifth
  testing-aid key modelled on `ped_stop_test`'s own shape (see D16-7 below), cleared at every
  take alongside it. Trace: `step_wanted` writes `nx.dbg_spare`/`nx.dbg_floor_f`, but **this was
  wrongly reported as "both added to `M.trace_fields`" in this section's first pass -- they were
  not.** Required Fix 1 of `review-stage5-amendment16.md` caught the gap (neither key reached a
  real trace line, so `flight_test.py`'s `_break_poll` would have printed `spare_lo=n/a` on every
  real break) and it is fixed now: `ol_spare=%s ol_floor_f=%s` are appended to `M.trace_fields`'s
  format string and argument list, in the same pattern every other `ol_*` field uses, with a
  regression test that greps a real break's trace line for both keys (and was run against the
  pre-fix code to confirm it goes red there, not only green here).
- **D16-2** (`flight_law_one.lua`, `M.break_spare`): a new pure function, placed beside
  `M.sink_room` (it reads the same `room` argument). Verified against the plan's own reckoned
  points directly (`M.break_spare(319.0, -8.0, 400.0, 1.0, CFG, LIMITS)` ≈ 0 -- "gone 19 m above
  `L`" -- and the 4 m/s point at 4.7 m above `L`, both to within 0.05).
- **D16-4** (`flight_law_one.lua`, `floor_in_force`): took a third parameter, `cfg`
  (`profile.one_law`), nil for every caller that is not the one law's own `step_wanted`/`step_
  ground`, so today's law's two existing call sites (none -- it has its own separate code) are
  unaffected. Both one-law call sites (`floor_line`, `step_ground`'s `g.f_eff`) now pass
  `profile.one_law`, so the ground-ahead need reads the same raised floor a break sets, as the
  plan's own second-order note says.
- **D16-3** (`flight_law_one.lua`, `slack_targets`): took one more parameter, `spare`. Outside a
  break the function is unchanged bit for bit (confirmed by the full regression run below, not
  re-derived). In a break with the floor's need not binding: `t.f = 0` unconditionally (the
  pre-amendment code only zeroed it while actively accelerating under `break_speed_goal_kmh`);
  `t.u = spare + (1-spare)*ordinary`; `t.r = 1 - spare`. With the floor's need binding, the early
  return is untouched -- a protection is an input, never a break rule, matching (8)'s invariant.
- **D16-1** (`flight_control.lua`, `law_break_goal`): took a fifth parameter, `ias_now` (km/h),
  read **only** when `state.speed_goal_mps` is not finite (no stored goal at all). As revised by
  U110 ("keep the current set speed goal"), the pre-existing stored-goal branch is otherwise
  **unchanged** -- it already did exactly what the revision asks (`max(break_speed_goal_kmh,
  stored goal)` once the stored goal is finite), so the bulk of D16-1 as first drafted (an IAS
  argument used whenever no speed was given) was **not built**; only the no-stored-goal fallback
  is new. Threaded through `apply_desired_changes_to_law`'s new `ias_now_kmh` parameter, gated to
  `fc_law_kind == "one"` at the one call site (`run_active_frame`) so today's law never receives
  it and stays bit for bit without the argument at all (confirmed: `test_without_ias_now_todays_
  call_shape_is_unchanged`).
- **D16-5** (`flight_control.lua`): `law_break_roll_out(state, measured, limits, profile)`, a
  **pure** function (no module local read inside it -- the "still the break's own" gating moved
  to a new `seam_break_roll_out(measured)` wrapper that reads/clears the module locals
  `fc_break_stamp_alt`/`fc_applied_stamp_alt` and writes `flight_desired`). New module local
  `fc_break_stamp_alt`, set when a break's own height write lands (`apply_desired_changes_to_
  law`'s `added_alt` branch) and cleared at: every `fc_law = nil` site (5), the take-seed site,
  and the roll-out's own write. Called from both break-ending paths: the in-band settle (shared
  code, gated `fc_law_kind == "one"` at the call) and an ordinary heading/turn command ending the
  break (`apply_desired_changes_to_law`, gated `fc_law_kind == "one"` in the condition itself).

### Deviation from the plan's first draft, found and corrected during this build

`law_break_roll_out` as first written read the module locals `fc_break_stamp_alt`/`fc_applied_
stamp_alt` directly (matching the plan's own wording, "checked by the caller"). That makes the
function **untestable directly** -- calling it from a standalone Lua harness with no module
state populated always finds `fc_break_stamp_alt == nil` and returns `state` unchanged, so a
direct-call test would be vacuously green regardless of the formula inside it (the `show the red`
rule: a test that cannot go red on its own mutation tests nothing). Refactored before writing any
test: `law_break_roll_out` is now pure (same posture as the other four `law_*` functions, `test_
flight_control_law.py`'s own stated convention), and `seam_break_roll_out` is the thin, module-
local wrapper the seam calls. Confirmed by `test_flight_control_break_roll_out_2026_12_14.py`
through both routes (the pure function directly, and the "still the break's own" gate through the
full module via the production `set_desired`/`run_flight_control` path).

## D16-7: testing aids

- `lift_short_test` (`flight_profile.lua`, `debug_api.lua`, the take-reset in `flight_control.
  lua`): the collective's top read lower, via a new `M.line_top`/updated `M.collective_rates`/
  `M.collective_ceiling` (a fourth return, `top`, threaded through `step_wanted`). Reused by
  test (dh)/(di) on the toy instead of a second, toy-only `c_top` option --
  see "Deviation" below.
- The toy's own `c_top`, the debug tool's break print-out, and `flight_test.py`'s control-left
  guard for card 13 are **not built**. Card 13 itself is a live-flight card, out of this task's
  scope (the brief's D16-0 to D16-7 covers the law and test infrastructure, not the flight card);
  the debug-tool print-out and the flight_test.py guard are flight-card support with no test of
  their own in this stage's test list, so building them now would be unreviewed, unflown code
  ahead of the card that would exercise it. **Reported, not silently skipped.**

### Deviation: no separate toy `c_top`

The plan's test section (5) asks for "a collective top (`c_top`) that the lines read, for a
shortage" on the toy. `D16-7`'s own `lift_short_test` is the identical mechanism, built for the
production in-flight key, reading through the exact code path (`M.collective_rates`'s new `top`
line) the toy already exercises via `with_cfg({ lift_short_test = X })`. Building a second,
toy-only option that did the same thing a different way would be two shortage mechanisms for one
purpose -- the project's own "do not reinvent the wheel" rule. Tests (dh)/(di) use `with_cfg`
directly; verified closed-loop on the toy before writing their assertions (see below).

## The replay tool

`tools/replay_one_law.py` needs **no code change**: its trace-line parser (`_TOKEN`, a generic
`key=value` regex) and `num(record, label)` read any key by name, with no fixed allowlist of
`ol_*` fields. `ol_spare` and `ol_floor_f` are available to it the moment a log carries them --
confirmed by reading the parser, not assumed.

## Tests (de) to (dl)

Closed loop run on the toy before every assertion (memory: `one-law-slow-flight-traps`,
`bench-diff-by-recording-lua-driver-outputs`). Two real traps found this way, both fixed before
the tests were written as currently committed:

1. **The height generator's own catch-up error dominates `a_u`** when a break's `alt_goal_m` is
   set directly on the state (bypassing `law_apply_goal`) without the take itself having been
   seeded at that height: the reference (`ref_h`) starts at the take's own height and travels
   toward the new goal at its own bounded pace, so an artificial "jump" (e.g. take at 500 m,
   goal set to 10 m) produces a huge position error that saturates `a_u` at its ceiling
   regardless of the real floor/sink scenario being tested -- found only by instrumenting `a_lo`/
   `a_u`/`a_need_binds` directly and seeing `a_u = 9.81` (the clamp ceiling) on every step.
   Fixed: `_slack_after_break`'s helper now seeds `take()` at the scenario's own height/sink so
   the reference starts there, matching what it is testing.
2. **A roll-in transient reads as "bank eased" if sampled too early.** D16-0's own table says the
   roll-in to 40° takes 3.5-4.5 s at 150-200 km/h; a `bankmin` window starting at `t > 2.0 s`
   (test (dh)) caught the climb-out itself, reading ~12° where the steady turn (after 5 s) reads
   ~39-40°. Moved the window to `t > 5.0 s`.

- **(de)**: `test_de_the_base_table_law_unchanged`, a quick in-suite sample (three speeds, both
  directions, 500 m) of the bench script above -- nothing asserted, the law unchanged.
- **(df)**: `TestDf_BreakSpare` -- `M.break_spare` directly: level/above (1), both reckoned
  points, at/under `L` (0), the nearer line, closing with `sink_room`, every non-finite/off case,
  and the non-finite-clearance fallback (does not zero the spare, unlike loss/arrest).
- **(dg)**: `TestDg_SlackRow` -- spare 1 (bank 0, height full), spare 0 via sink-room closing
  (bank 1), the floor's need binding (height 0, bank 1, speed as built), speed never giving in a
  break even held faster than 200. The stored-slack rate bound (`slack_rate_per_s`) is checked on
  every case via `_slack_after_break`'s own `worst_r` accumulator.
- **(dh)**: `TestDh_PowerShortAtHeight` -- `lift_short_test` 0.4 at 200 km/h/500 m, left and
  right: no handback, control left above 0.4, bank within 45°, the steady turn (after 5 s) at or
  above 35°, height lost under 50 m, speed within 3 %. The counterfactual (`break_spare` 0) is
  measured against the built case, not re-derived: less height lost, a lower steady bank.
- **(di)**: `TestDi_TheClearance` -- the same shortage from 150 m: never under 95 m.
- **(dj)**: `TestDj_TheLowBreak` -- 60 m from 150/200 km/h, left and right: never under 47.5 m,
  within 10 % of 60 m at the end (no xfail, confirming D16-0's own finding that the one law never
  reproduces today's law's 47.31 m dip); printed from 100 km/h as the plan asks.
- **(dk)**: `TestD16_1SpeedGoalKeepsTheSetGoal` (new file,
  `test_flight_control_break_roll_out_2026_12_14.py`) -- every worked case from the "Amendment 16
  answered" revision: 120→200, 230-with-250-stored→unchanged (U110's own case), 220-with-150-
  stored→200, no-stored-goal→`ias_now` (230→230, 290→290 unclamped here, the 280 km/h ceiling
  reads downstream per the whole-plan check), a spoken speed left alone, non-finite `ias_now`
  with no stored goal (`as built`), and the bare 4-argument call shape.
- **(dl)**: `TestD16_5RollOutHoldsTheEndState` (same file) -- the pure function's own contract
  (stopping height vs. entry height, the floor clamp, non-finite `h`/`w` writing nothing) plus two
  full-seam tests through the real production path (`set_desired`/`run_flight_control`, the real
  `flight_law_one.lua` and shipped profile loaded the way `test_flight_control_one_law_seam.py`'s
  own `_REAL_ONE_LAW` does): a height spoken mid-break is kept (the "still the break's own" gate
  holds), and the counterfactual -- nothing spoken -- rolls out to the stopping height, checked
  against `law_stopping_height`'s own formula, not re-derived.

## (dm): the regime of 1.13, the gate before the card

Built by adding five new `_PITCH_UPS` entries (`P1 40 deg break left at 200 km/h`, `P1 40 deg
break right/left at 250 km/h`, `P1 40 deg break right/left at 280 km/h`; the original 200 km/h
entry, one direction, stands unchanged) to the existing `test_o4_the_bench_gate`
parametrization, which already runs every case on both toy nose settings (measured 1.04 s at
0.92; inferred 0.65 s at 0.96) and asserts the (o4) pass criteria. `c` at 250/280 km/h is `C6`'s
own value elsewhere in this file (0.50/0.66 -- the values amendment 6's cards tuned); 200 km/h
keeps flight 1's own measured 0.40.

**Numbers (measured, not tuned; nothing missed its gate):**

| case | setting | min_left | nose range | handback |
|---|---|---|---|---|
| 200 km/h (original, one direction) | measured | 0.602 | -3.42 to -1.29 | nil |
| 200 km/h (original, one direction) | inferred | 0.602 | -3.43 to -1.35 | nil |
| 200 km/h left | measured | 0.617 | -3.54 to -1.24 | nil |
| 200 km/h left | inferred | 0.617 | -3.55 to -1.29 | nil |
| 250 km/h right | measured | 0.599 | -4.92 to -2.93 | nil |
| 250 km/h right | inferred | 0.599 | -4.92 to -2.97 | nil |
| 250 km/h left | measured | 0.614 | -4.98 to -2.91 | nil |
| 250 km/h left | inferred | 0.614 | -4.99 to -2.95 | nil |
| 280 km/h right | measured | 0.599 | -7.12 to -4.37 | nil |
| 280 km/h right | inferred | 0.598 | -7.13 to -4.28 | nil |
| 280 km/h left | measured | 0.614 | -7.13 to -4.41 | nil |
| 280 km/h left | inferred | 0.614 | -7.14 to -4.35 | nil |

Every case: control left stays well above 0.4 (0.598-0.617), the nose stays well inside ±20°
(-7.14 to -1.24°), no hand-back anywhere. **Nothing missed its gate; nothing was tuned.**

## (dn): in a row, calm both ways

`TestDn_InARowCalmBothWays`, a raw driver (`_DN_SEQUENCE`, not `T.run_case`, since a new goal is
issued mid-run from the driver itself): left, right, left at 200 km/h with the toy's pedal-moved
nose on (`T.YAW_FIT[200]`), each new break set directly on state the moment `state.in_band_
heading` reads true, the third ("left") reversed to right 3 s into its own turn. Two toy-level
traps found and fixed before any assertion (see the memory file, item 4 and 5 below).

- No hand-back through the whole 90 s sequence; bank never exceeds 45°.
- "No swing that keeps its size" is operationalised as **settled**, not literally ringing-free:
  the pitch and bank ranges over the final 5 s of the run are both under 1° (measured: ~0.0004°
  and ~0.0001°) -- a genuinely settled state, not a standing oscillation. A stricter per-swing
  decay check was considered (tracking successive extrema amplitudes) and dropped: each phase
  transition legitimately re-excites the system, so a whole-run decay check would conflate
  forcing with ringing: the settled-tail check is the test for "no sustained swing" that does not
  have this false-positive risk.
- Left/right asymmetry: the break's own band-time difference (200 km/h, yaw fit on, 14.972 s
  right vs 13.794 s left = 1.178 s) is checked against a freshly-measured **ordinary** 90°
  turn's own left/right difference under the same conditions (25.118 s vs 25.536 s = 0.418 s) --
  the plan names no specific bench figure for "an ordinary turn's left and right" at 200 km/h
  with the pedal-moved nose on, so this is a first cut (`break_asym < 5 * turn_asym + 0.5`),
  documented as such rather than invented silently.

## (do): from slow

`TestDo_FromSlow`, reusing amendment 14's own slow-flight harness (`s7`/`hov`, which already
tracks every field this test needs) rather than building a parallel one. The break's own three
goals (heading, height, and the speed goal `law_break_goal` itself would write -- the toy drives
`flight_law_one.lua` directly, never through `flight_control.lua`'s seam, so the speed write has
to be given by hand here, unlike the seam-level tests) are set on the toy state directly.
Called at 60 km/h and in the hover, 90 s: `handback == nil`, every command finite, the pedal
never past its stop (`pmin` 0.070/0.073, both ≥ 0), 200 km/h reached (`ias_end` 200.0/198.2 km/h).
The speed-up for control did not fire in either case (`fired_n = 0`) -- read as "as built,"
not asserted either way, since forcing it to fire needs a different scenario and the plan's own
words for (do) are "sanity, not a timing."

## (cl): the digest

The plan's own words: "every case with no break in it is bit for bit. Cases with a break that
change are listed with their difference." Built as `plans/flight-law-one-law/bench/
stage5_digest.lua`: loads the base commit's (`90443027`, this amendment's dispatched base)
`flight_law_one.lua` alongside the working tree's, runs an identical batch of toy cases through
both, and diffs every step's output to full precision.

```
hold 200 km/h, 500 m, 30 s                    bit for bit (789 steps, hb=nil)
hold 250 km/h, 500 m, 30 s                    bit for bit (789 steps, hb=nil)
hold 280 km/h, 500 m, 30 s                    bit for bit (789 steps, hb=nil)
ordinary turn 90 deg at 200 km/h              bit for bit (789 steps, hb=nil)
climb from level at 275 km/h                  bit for bit (789 steps, hb=nil)
speed up 150 to 250 km/h                      bit for bit (1053 steps, hb=nil)
40 deg break left at 200 km/h, 500 m          DIFFERS at step 132 (new hb=nil, old hb=nil)
40 deg break right at 200 km/h, 500 m         bit for bit (789 steps, hb=nil)
40 deg break left at 250 km/h, 500 m          DIFFERS at step 76 (new hb=nil, old hb=nil)
40 deg break left at 60 m (low break)         DIFFERS at step 132 (new hb=nil, old hb=nil)
```

Every case with no break: **bit for bit**, exactly as the plan requires. Two of the three break
cases that change differ by a few thousandths in the collective (e.g. 0.882079 vs 0.883554 at
step 132) -- consistent with D16-3's own change (speed never gives in a break, where before it
only stopped giving while actively accelerating; at these cases' steady 200/250 km/h, "held
speed lends its unused 10%" was the pre-amendment behaviour, now zeroed unconditionally). **The
right-direction 200 km/h case stays bit for bit**, because the toy's own left/right asymmetry
(the anti-torque/pedal cross-coupling cells are not symmetric) means that case never actually
invokes `M.share_lift`'s sharing branch at all -- the slack values it carries are inert there,
so a change to them produces no observable difference. Checked, not assumed: `nx.dbg_share_k`
read 0 throughout that run. The 60 m low-break case differs for the same reason as the 200 km/h
left case (same speed/direction, lower height; the dip behaviour itself, per D16-0, does not
reproduce today's law's defect either way).

## D16-7's main-loop aids (body-layer, `tools/flight_test.py`)

- **(3) The control-left guard**: `Guard._run` now trips on `ol_left < GUARD_CONTROL_LEFT_MIN`
  (0.4) whenever that field is a number (the one law's own trace field, present only while it
  flies; absent under today's law, so the check is silently skipped there rather than tripping on
  a missing value). Confirmed the key: `flight_control.lua`'s `format_trace_line` appends `flight_
  law_one.trace_fields`'s output to the SAME line the collector's `parse_trace_line` (`aircraft-
  layer/src/collector/debug_buffer.py`) already parses generically (`key=value` tokens, no fixed
  allowlist) -- `ol_left` reaches `flight_test.py`'s `latest()` row with no further wiring needed,
  the same property the replay tool's parser has (noted above for D16-6).
- **(2) The break manoeuvre and its print-out**: `break left|right|away` (new CLI subcommand),
  through the voice matcher's real phrases (`config/rules/flight.lua`'s `cbtm_break`/`cbtm_break_
  away`: "break turn left/right" / "break away"), tracked by a new `_break_poll` helper and
  printed per D16-7(2)'s own list: the bank's top, the height at the call/lowest/at 20 s after
  the end, the speed's lowest/highest, the collective's top, control left's lowest, the largest
  pitch rate, the nose's range, pedal left's lowest, the rotor RPM's lowest, `ol_spare`'s lowest.
  **One approximation, disclosed in the printed line itself** ("bank-return approximation"):
  "seconds to the band" has no field of its own on this trace row (`fc_in_band_heading` lives on
  a different status channel `belief/flight_control.py:518` reads, not the `/debug/trace` row
  this tool polls) -- approximated as the bank returning under 5° after having passed 25°, which
  is what a break's own roll-out looks like on this row. Not flown (no live DCS session in this
  task); the checks below are static (syntax, ruff, mypy) and the full body-layer suite staying
  green, not a flight of the new subcommand itself.

## Not built in this pass

- Card 13 itself (the live flight card document) -- the main loop's, per the coordinator's own
  instruction.

## Review fixes (`review-stage5-amendment16.md`, APPROVED WITH MINOR FIXES)

Required Fix 1 (the trace fields) is covered above. Required Fix 2: **this section previously
claimed `ruff format --check` passed on the touched/new test files; it did not.** Re-run directly
(not trusted from memory, which is exactly how the first pass's wrong claim happened):
`ruff format --check tests/test_flight_law_one_lua.py` reported 1 file would be reformatted (a
double blank line and the five new 250/280 km/h `_PITCH_UPS` entries as single-line tuples where
the formatter wants them expanded). Fixed with `ruff format`, now passing. Adding `ol_spare`/
`ol_floor_f` to `M.trace_fields` also shifted every pre-existing position-from-the-end index in
four other tests that locate a field by counting backward from the end of a `trace_fields` call's
token list (`test_the_trace_carries_the_lift_and_the_open_end`, `..._the_speed_goal_flown`,
`..._the_slow_flight_fields`, `..._the_sideslip_at_rest_in_use`) -- each offset moved back by 2
to land on the same field again; no assertion's meaning changed, only the arithmetic locating it,
the same maintenance each prior amendment that appended trace fields needed (their own docstrings
already anticipate it, e.g. "ends with `ol_beta_use`" -> "before amendment 16's two trailing
fields").

## Checks (re-run after both fixes)

- `ruff format --check` over every touched file (`tests/test_flight_law_one_lua.py`,
  `flight_law_one.lua`, `tools/flight_test.py`, and a whole-tree `ruff format --check .` in
  `aircraft-layer`): pass; the whole-tree run's one remaining hit
  (`research/2026-10-06-unit-id-join-reduce.py`) is pre-existing debt this diff never touched,
  confirmed by `git diff` showing no change to that file.
- `ruff check`: pass on every touched file.
- `mypy src` (from `aircraft-layer/`): pass, no issues (32 source files).
- `mypy src` (from `body-layer/`): pass, no issues (103 source files; unchanged by this pass).
- `luac5.1 -p flight_law_one.lua`: pass (syntax only, same check the Reviewer ran over every
  touched `.lua` file).
- `.claude/scripts/fast-tests.sh aircraft-layer`: 2361 passed, 18 xfailed (no regressions; one
  more than the prior pass's 2360, the new trace-fields regression test).
- Full `test_flight_law_one_lua.py` run directly (not `-m "not slow"`): 607 passed, 16 xfailed
  (606 + the new regression test), including the four position-shifted tests confirmed passing
  again.
- The new regression test confirmed falsifiable: run against the pre-fix `flight_law_one.lua`
  (via `git stash` on that one file, then restored and the stash dropped), it failed exactly as
  expected (`has_spare == "false"`), then passed again once restored.

## Worktree note

This worktree (`/Users/sg/Code/DCS-petrobrain-bl-b154`) had no `aircraft-layer/.venv` or
`body-layer/.venv` at all. Symlinked both to the root checkout's own venvs
(`/Users/sg/Code/DCS-petrobrain/{aircraft-layer,body-layer}/.venv`) for running checks; both are
`.gitignore`d (confirmed via `git status --ignored=matching`) and not staged.
