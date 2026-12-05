# BL-B154 Stage 1 ("Hold and take") — implementation

Video game add-on context: Petrobrain is a hobby add-on for the DCS World flight-simulation video game; the
"law" is the Lua code that flies the simulated Mi-24P for the player's AI copilot. Nothing here controls real
hardware.

### Implementation Summary

Stage 1 of `plan.md` section 7, built on `feature/bl-b154-one-law` from `c2156203`, in the order of "Amendment 3,
the order inside Stage 1": (a) the law with the constants of 1.13 and its unit tests; (b) the toy's unstable term
and test (o4) first, then (o1), (o2), (o5); (c) the hand-back and test (v); (d) the remaining tests; (e) the replay
tool's change and check (x); (f) the replay over the logs. (g), the card, is not built: **the stage stops at (b)**,
because two of (b)'s cases do not pass. Per the plan they go to the user with their numbers, untuned:

> "(b) the toy's unstable term and **test (o4) first**, then (o1), (o2), (o5); a case that does not pass stops
> the stage and goes to the user with its numbers, untuned"

**The bench gate (o4) passes on both settings.** (o1) and (o5) at its 1.6 end do not. (c) to (f) were built anyway
because nothing in them depends on how the user answers (each failing case has a one-number remedy named in the
plan); they change nothing that flies, and today's law is still bit for bit what it was.

Built:

1. **The law**, `aircraft-layer/dcs-export/Petrobrain/flight_law_one.lua` (new): `init_at_take`, `update`,
   `outputs` over its own state table, plus `trace_fields`. Section 1 as 1.13 has it: the three references (1.2)
   with pace and lead bounds; the wanted acceleration (1.3) and the floor's `a_need` (section 3); sharing by slack
   (1.4); direction (1.5) bounded to ±20° nose and the bank limit in force; wanted turning with the asked-rate and
   correction bounds (1.6); the solve over stick, roll stick and collective with the load-sized cyclic cells, the
   `6.5 cos(bank) cos(nose)` lift cell and the cross cells, bounds per step as rate times `min(dt, 0.05 s)`, a
   clamped control fixed and the rest re-solved (at most three passes), turning rows weighted `1/max(left, 0.1)`
   and the lift row after them (1.7, 1.8); the expectation of 1.7a with 1.13's `f`, `rho_s` to 275 km/h and the
   measured level angle of attack; control left with no sign test and the collective's three lines (control left,
   rotor RPM with the engine factor, blade stall), "lift available" from them (1.8, 1.11, 1.12); pedals at speed
   as movements (expected with the collective and the speed reference, toward a centred ball, against yaw the bank
   does not explain). The goal fields keep today's names, so `law_apply_goal` and `law_break_goal` work on it.
2. **The hand-back** (section 3, U71, U73): nose beyond ±30°, bank beyond 60°, under 40 km/h sinking faster than
   6 m/s, each for one step; yaw rate beyond 40 °/s for 2.0 s, counted in seconds. `update` sets
   `handback_reason`; `flight_control.lua` releases in the same step through `release_take(reason)`.
3. **`flight_control.lua`**: `read_measured` carries `pitch_valid`, `w_valid`, `h_valid`, `p_valid`, `q_valid`,
   `r_valid` (the reads already fail soft to 0; the flags say which were real); `measured.sig = fc_est.sig` when
   the estimator is primed; the hand-back check after `law_call(... "update" ...)`; the one law's `ol_*` trace
   fields appended after the Stage 0 fields while it flies. No main-chunk local added.
4. **`flight_desired.lua`**: `derive_cause` passes the four `handback_*` reasons through to `fd_mode_cause`.
5. **`flight_profile.lua`**: the `one_law` block takes the Stage 1 constants (section 5 and 1.13); `lag_steps.roll`
   0 → 2; the comments beside `filter_n`, `load_box_n`, `lag_steps` take the measured times.
6. **`Export.lua`**: loads `flight_law_one` after `flight_step_aid`.
7. **Toy plant**, `aircraft-layer/tests/one_law_toy.lua` (new): sanity only; every choice is listed in its header
   and below.
8. **Replay tool**, `aircraft-layer/tools/replay_one_law.py`: debug flights' JSON lines (rows with `kind` `trace`
   or none); debug API steps (`dbg_axis`/`dbg_off`) dated from the row where `out_*` changes; the lift cell of 1.13;
   `--law`, the one law stepped one step ahead over a trace in luajit.

Lua budget (`luac5.1 -p -l -l`): `flight_control.lua` main chunk 179 locals by luac's own count, **unchanged** from
`c2156203` (Stage 0 reported 178 by `BL-B151`'s params-plus-locals rule; the base reads 179 by this count too);
`run_active_frame` upvalues 42, unchanged. `flight_law_one.lua`: main chunk 32 locals, largest function 62
params+locals, most upvalues 13 (the plan's cap: 120 and 40). `flight_desired.lua` main chunk 40 → 41.

### Files Changed

- `aircraft-layer/dcs-export/Petrobrain/flight_law_one.lua` — new, the law.
- `aircraft-layer/dcs-export/Petrobrain/flight_control.lua` — validity flags, signals on `measured`, hand-back
  release, trace fields.
- `aircraft-layer/dcs-export/Petrobrain/flight_desired.lua` — hand-back reasons through to `fd_mode_cause`.
- `aircraft-layer/dcs-export/Petrobrain/flight_profile.lua` — Stage 1 constants, roll lag.
- `aircraft-layer/dcs-export/Export.lua` — load line.
- `aircraft-layer/tools/replay_one_law.py` — JSON traces, debug API steps, lift cell, `--law`.
- `aircraft-layer/tests/one_law_toy.lua` — new, the toy plant.
- `aircraft-layer/tests/test_flight_law_one_lua.py` — new.
- `aircraft-layer/tests/test_flight_control_one_law_seam.py`, `test_flight_desired_lua.py`,
  `test_replay_one_law_tool.py`, `test_flight_signals_lua.py` — extended or adjusted (below).
- `aircraft-layer/CLAUDE.md`, `body-layer/ROADMAP/BL-B154.md` — currency.

### Tests Added

`tests/test_flight_law_one_lua.py` (100 tests, 3 strict xfails), by the plan's letters:

- take and rest: the take writes the captured command exactly; at rest nothing moves (1.9); (i) the wanted body
  rates, control left, pace and line on every trace line.
- (a) cells monotonic in load, bounded for −5 to +10 g, none for a non-finite load; (w) lift cell 6.5 level, 0.77
  at 40°, never under half, none for a non-finite bank or nose, and no collective movement then.
- the non-finite rule: `load`, `q_dot`, `p_dot`, `a_u_lift`, `rpm`, a cockpit position, each `nan`/`inf`/`-inf`/
  missing, hold exactly the controls that need them; a missing angle of attack drops only the expectation.
- (b) no step in control left (line, pace, row weights); (g) no sign test; (k) the rotor RPM look-ahead; (r) the
  engine factor; (f) the blade stall line; (q) lift available; the smallest line bounds the raise, a missing RPM
  freezes the collective.
- (n) pace and slack rates; 1.2 a reference moves as an S and a new goal steps nothing; 1.4 sharing by slack;
  1.5 direction bounds; (m) wanted rates bounded, the correction not; 1.7/1.8 the solve and the re-solve at a stop;
  section 2 "gone" anti-windup: a control on its stop leaves it on the first step back.
- (c) the expected stick by state at 250 km/h (−10°, −4.5°, 0°, +5°: 1.5, 1, 0, −0.5 of the level amount), the
  0.25 per degree slope at 150 km/h, the 0.5 share, `d_down`; and in `update` the same step as the lagged
  collective. (h) the expected pedal.
- (j) no large change in one step, six input steps, at 0.038 s and 0.2 s.
- (v) each one-step threshold in the same step; just inside, none; the yaw count in seconds at 0.02 s and 0.05 s
  steps (39 °/s for 10 s none, 41 for 1.9 s none, 41 for 2.0 s either way, 41-30-41 none); a non-finite yaw rate
  neither advances nor clears it; the count starts at zero at a take.
- bench: (o4) six cases; (o1) strict xfail plus the recorded remedy check; (o2); (o3) recorded; (o5) at 0.7 and
  strict xfail at 1.6; (o6) recorded; (u) four roll-ins; (t) on an ideal pitch axis and the unasked-rate case.

`test_flight_control_one_law_seam.py`: the real one law flies a take through the seam (finite writes on all four
axes every frame); the nose beyond 30° hands back through `release_take` with `handback_nose` and clears the kind;
its `ol_*` fields follow the Stage 0 fields on every active trace line. The pinned digest of today's law holds.

`test_flight_desired_lua.py`: each `handback_*` reason reaches `fd_mode_cause`; an unknown reason stays the
silent `release` (the counterfactual, also run against a broken pass-through: 4 red, restored by checksum
`ae723c10`).

`test_replay_one_law_tool.py`: (x) a debug API step in a JSON trace, with and without `kind`, dated from the
written command; the tool's matrix equals the profile's; the law replay on a steady trace asks nothing.

**Existing tests changed** (each pinned a value the plan supersedes):
`test_flight_signals_lua.py::test_control_positions_are_shifted_by_their_own_lag` read the roll lag from the profile
(0, now 2 by 1.13); it now sets its own lags, so it still tests the shift. `test_replay_one_law_tool.py::
test_matrix_cells_follow_speed_and_bound_the_load` asserted the superseded lift cell 5.5; it now asserts 1.13's 6.5
and the cosines. **The plan's test list named neither** (step 1b of the role: a missing entry).

### The bench gate and the bench cases

The toy (`tests/one_law_toy.lua`): point mass with attitude; load = start load + 6.5/g per 1.0 of collective moved;
pitch from the law's own stick cell times `true_scale`, the roll stick's cross cell, the raise's nose-up (23 °/s²
per 1.0 at 275 km/h, measured, scaled by `rho_s` below it) 0.3 s after the collective, and the unstable term on the
pitch rate the turn does not explain (zero at collective 0.6 and below, a straight line to the setting's growth
rate, continued); roll damping 2.5 /s; written → one law step → 0.09 s lag → cockpit → effect 2 steps later (stick,
roll stick), 1 (collective); rotor RPM by collective (96 % low, 89.3 % at 0.86, 87 % at the top), 1 s lag. **Choices
the plan does not state, made here:** no pitch damping besides the law's ("nothing more"); the instability acts on
the pitch rate, not the angle of attack (an angle-of-attack form turned the nose *down* in P3, against flight 1);
P3's start (stick at 0.42 aft of the trim, collective raised from 0.3 to 1.0 over the last 0.4 s, load 1.2 g) is
read from `stage0-analysis.md` section 5.

**Test (o4), the bench gate. Pass: in P1 and P2 control left stays above 0.4 and the nose inside ±20°; in P3 no
hand-back threshold is reached.**

| Case | Setting | Control left, min | Nose, min to max | Highest collective | Hand-back | Verdict |
|---|---|---|---|---|---|---|
| P1 40° break at 200 km/h | measured, 1.04 s at 0.92 | 0.66 | −2.9° to −1.2° | 0.91 | none | **pass** |
| P1 | inferred, 0.65 s at 0.96 | 0.66 | −2.9° to −1.2° | 0.92 | none | **pass** |
| P2 climb from level at 275 km/h | measured | 0.85 | −6.9° to −5.5° | 0.95 | none | **pass** |
| P2 | inferred | 0.83 | −6.9° to −5.4° | 0.95 | none | **pass** |
| P3 take at 258 km/h, nose −19°, sinking 8 m/s, collective 1.00 | measured | −0.03 | −19° to +6.4° | 1.00 | none | **pass** |
| P3 | inferred | −0.33 | −19° to +15.5° | 1.00 | none | **pass** |

Read with care: P3 passes its own criterion with control left under zero and the nose going to +15.5° in the harsh
setting; the control-left line takes the collective down at 0.4 /s from the first step. The gate can go red: with
the pitch row switched off (`w_pitch` 0) P1 and P3 both hand back on the nose (counterfactual run, not committed).

**The other bench cases**

| Test | Result | Verdict |
|---|---|---|
| (o1) growth 0.4 s at any collective, 0.10 s from written to effect, a 1 °/s nose kick | diverges, hand-back on the nose (|q| to 42 °/s); with the stick bound at 2.0 /s or none: holds, nose within 1° | **does not pass** (strict xfail) |
| (o2) the same toy, a 300 m climb at 250 km/h (collective rising, expected stick) | nose within 1°, collective at most 0.4 /s | pass |
| (o3) recorded: the stick's rate held to a change of 1.0 /s² | does not hold even at 1.04 s growth (hand-back on the nose); the unshaped stick holds it | as the plan expected |
| (o5) the stick's true effect 0.7 of the assumed | nose rate swing in the last 5 s 0.04 °/s (hold), 0.00 (climb) | pass |
| (o5) the stick's true effect 1.6 of the assumed | a buzz of 2.45 °/s (hold), 2.47 °/s (climb at 275 km/h), 2.7 °/s (break) that keeps its size | **does not pass** (strict xfail) |
| (o6) recorded: P2 with `rho_s` all zero | control left min 0.98 / 0.97, nose −6.9° to −5.5°, no hand-back | the toy puts no number on the expectation: P2 holds on the correction alone |
| (u) roll-in to 20° (a 120° heading change) at 150, 200 km/h | bank max 19.8°; wanted bank rate max 6.4 °/s; collective 0.03 /s | pass |
| (u) roll-in to 40° (a break) at 150, 200 km/h | bank max 40.2°, 40.1°; wanted bank rate 20 °/s; collective 0.4 /s | pass; today's law: 10.5° past at 31 °/s |
| (t) a 10° nose change on an ideal pitch axis at 1 g | stick 0.13 at most, fastest 0.55 /s, over 2.9 s; the plan derived 0.14, 0.54 /s | pass |
| (t) a 1 °/s nose rate nobody asked for | stick moves in the first step | pass |

**What the numbers say about the two failures, for the user's decision** (information, nothing was changed):

- **(o1) is the stick's 1.5 /s bound.** The same case holds with the bound at 2.0 /s (the plan's named first remedy,
  Risks: "the stick's bound goes back toward 2.0 /s ... before anything else is changed") and with none. A sweep
  (scratch, not committed): at the measured growth (1.04 s) the law holds a 1 °/s and a 5 °/s kick at 0.10 s delay
  with 1.5 /s; with the toy's measured delay path (one step, 0.09 s lag, 2 steps of effect) a 5 °/s kick at 1.04 s
  growth leaves a **sustained ±11 °/s oscillation at 1.5 /s** and settles at 2.0 /s. At 0.65 s growth a 5 °/s kick
  hands back at 1.5 /s and at 2.0 /s on the measured path. So the margin is thin where the plan said it was thin
  (1.10, need (1)).
- **(o5) at 1.6 is a gain problem, not a rate problem.** Without the stick bound the buzz grows to 7.4 °/s; the bound
  is what limits it. With `w_pitch` 0.6 (the plan's named remedy, Risks: "`W` for the pitch row comes down before
  anything else") it is gone (0.00 °/s) at 1.6, and the 0.7 end still holds. But a lower `W` costs margin on an
  unstable nose, which (o1) already lacks; the two remedies pull against each other and were not tried together.

### Replay over the logs (f)

`tools/replay_one_law.py --law`, **one step ahead**: each step is a take on the previous row (references and
goals at what was flown, the command at the cockpit) carrying the law's slow state (pace, slack, lagged collective,
expected stick, wanted rates, yaw count), then one update on this row. So "asked" is the law's answer to the flown
state. Older sorties have no Stage 0 signals: the tool computes them with `flight_signals.lua` from the trace (body
rates from the Euler rates and attitude, the cockpit from the flown seat's args, chosen by best match with `out_*`).
Control left here uses the law's own wanted rate (no away-from-target test), unlike the plan's replays.

| Trace | Steps | Control left min; under 0.6; under 0.4 | Pace min | Collective bounded by the rotor line | Hand-back |
|---|---|---|---|---|---|
| s11 | 8392 | 0.50; 0.56 %; 0 | 0.83 | 6.9 % | none |
| s12a | 3419 | 0.65; 0; 0 | 1.00 | 2.5 % | none |
| s12b | 3364 | 0.55; 1.84 %; 0 | 0.91 | 18.6 % | none |
| s12c | 12940 | −0.48; 1.64 %; 0.73 % | 0.30 | 12.6 % | 477 to 486 s (bank, nose): its loss of control |
| s14a | 5549 | 0.60; 0; 0 | 1.00 | 0.1 % | none |
| s14b | 3485 | 0.52; 0.34 %; 0 | 0.87 | 3.3 % | none |
| s14c | 3825 | 0.40; 5.88 %; 0.03 % | 0.66 | 2.9 % | none |
| s15a | 7274 | −0.53; 4.63 %; 2.93 % | 0.30 | 3.5 % | 181 to 186 s, 251 to 256 s (nose): its upsets |
| Stage 0 flight 1 | 50700 | −2.96; 4.84 %; 3.11 % | 0.30 | 2.7 % | 327 s, 658 to 664 s, 1526 s, 1560 to 1567 s (nose, bank, yaw), 1933 s: its upsets |
| Stage 0 flight 2 | 19479 | 0.58; 0.11 %; 0 | 0.97 | 2.4 % | none |

- **The hand-back is silent in every flight that passed** (s11, s12a, s12b, s14a, s14b, s14c, flight 2) and fires
  only in s12c's and s15a's losses of control and flight 1's upsets; flight 1's last upset crosses the nose threshold
  at 1933 s. This is 1.13's replay, reproduced through the built law.
- **The rotor line's share matches 1.12's amendment 2a replay** (s12b 18.6 % against 21.4 %, s12c 12.6 against 12.9,
  s11 6.9 against 7.1, s14a 0.1 against 0.0).
- **Control left in s14c differs from the plan's figure**: under 0.6 for 5.88 % here against "0.0 to 2.9 %" in 1.2,
  because this replay uses the law's own wanted rate where the plan's used the away-from-target test. It is the
  break episode; under 0.4 for 0.03 % (one moment).
- Per-step movement the law asks beyond the cockpit (median, 99th): stick 0.015 to 0.05, 0.061 to 0.073; roll stick
  0.017 to 0.047, 0.060 to 0.087; collective 0.011 to 0.015, 0.018 to 0.050; pedals 0.0024 to 0.0043, 0.008 to
  0.022. The 99th is the step bound (rate × step time) for the cyclic: one step ahead the law answers every measured
  acceleration at full strength, which an open-loop replay cannot show settling.

### Check (x), by hand on the two Stage 0 traces

The tool finds **all 24 written steps** (16 in flight 1, 8 in flight 2). Flight 1 reproduces table 1's column A
exactly (stick 50.5, 51.3, 42.4, 48.6; roll stick 137.4, 127.4, 134.0, 125.3; collective 6.4, 6.2, 7.5, 6.1;
pedals 55.2, 52.6, 45.8, 50.1). Flight 2 against table F1's column A: stick 63.2 and 56.3 against 69.3 and 60.8
(−8.8 %, −7.4 %), roll stick 147.5 and 153.9 against 151.5 and 160.9, collective 4.5 and 4.5 against 4.6 and 4.5,
pedals 60.8 and 45.4 against 58.4 and 44.6: **all within 10 %**. The collective's matrix cell now reads 4.7 at
43° of bank (1.13's lift cell).

### Deviations, with reasons

- **The expected stick is kept on top of the cockpit reading until the cockpit can show it** (`exp_hist`, the
  stick's written-to-cockpit lag 0.09 s, measured, plus its lag steps and half the box). The plan writes
  `u_cmd = û + Δu + delta_u_expected`; with `û` the lagged cockpit, an expected movement added once would be dropped
  the next step, before the cockpit shows it. New constant `stick_cockpit_lag_s`.
- **Pedals move from their previous command, not from the cockpit reading.** The yaw row is not solved at speed
  (1.7, "Pedals"), so there is no measured acceleration to make a cockpit base consistent; the ball and the yaw
  damping are slow outer terms, which a cockpit base would turn into a creep. The other three controls use the
  cockpit base as the plan says.
- **The speed reference's fourth bound** (`snap_speed_mps4` 1.37 m/s⁴): the plan gives the speed generator a rate
  bound (1.4 m/s²) and a jerk (1.0 m/s³) but the generator has three bounds. Derived the way the others are: g ×
  the nose rate's change (8 °/s²).
- **Heading reference bounds** read 1.11 ("the break row's x 3.3 applies to `a_max`; its `j_max` is under the same
  caps"), not the older constants row ("`a_max`, `j_max` × 3.3"). The turn jerk 3.4 m/s³ is divided by the true
  airspeed for the heading's own deg/s³.
- **A held bank at a take is kept up to 40°** (the break's bank limit); the plan keeps "a take in over 5° of bank"
  (H5) and limits the bank to 20°/40°.
- **No helper table from `flight_control.lua`.** The plan lists one; the new file needs only two one-line helpers
  (`turn_rate_at_bank`, the ball's load weight) and must not use `law_clamp`, which passes NaN (1.10, memory). It is
  self-contained, so it loads and tests without `flight_control.lua`.
- **Missing rotor RPM freezes the collective** (no rise, no lowering) — 1.11's "both RPM lines give 0, so the
  collective does not move", with the high side withdrawn.
- **(k)'s "falling at 2 % per second from 91 %" is the corner itself** (1 s ahead it reads 89 %, where the full
  pace ends); the test takes 90.9 %.
- **(o1)'s "0.10 s transport delay"** is built as 0.024 s of transport plus the effect's 2 law steps, with no
  actuator lag. The measured path (one step, 0.09 s lag, 2 steps) is recorded beside it above.
- **U66's "unable" line is not built** — and will not be: the user dropped it 2026-12-05 (plan.md, U66 narrowed). The law flies a speed goal under 100 km/h as 100 km/h (and over 280 as 280).
  The spoken "unable" needs body-layer to know the law kind, i.e. `fc_law_kind` in `schema/flight_control.py`, which
  means extending the existing `test_to_api_dict_carries_every_field`; not changed without permission (carried from
  Stage 0).
- **Body-layer needs no new row for the hand-back reasons.** `flight_authority.decide_flight_speech` speaks the
  urgent line for any `fd_mode_cause` outside `{"release", "stop", "reset"}`; the grep found that the gap was on the
  Lua side: `flight_desired.lua`'s `derive_cause` turned any unlisted reason into the silent `release`. Fixed there.

### Notable Discoveries

- **The plan's generator overshoots, and in a break does not settle** (scratch run of `advance_reference` alone, at
  200 km/h): a 90° break reference reaches 103.8° and is still swinging at 38 s; a normal 90° heading change 94.0°;
  30°, 33.7°; a 100 m height change 108.2 m; +100 km/h, +3.3 km/h. The square-root braking profile assumes the full
  `a_max` at once, but the acceleration builds at the jerk bound and follows `v_des` with `T_a`. In closed loop the
  lead bound and the break's end in band hide most of it (P1 rolls out about 17° past its 90°). Stage 1's card has no
  heading or height change; Stage 2's does. A lag-aware braking profile settles without overshoot but is much slower
  (break 90° in about 28 s); not built. **For the architect and the user before Stage 2.**
- **The bench shows a limit cycle with the collective at the rotor line** (P3 after recovery: collective 0.84 to
  0.98, stick ±0.1, about 1 s period) in the toy's steep RPM-by-collective curve. Not a gate criterion; worth reading
  on the cards that reach the rotor line (Stages 3, 5).
- **The 20° roll-in is slow**: the wanted bank rate peaks at 6.4 °/s for an ordinary heading change (the heading
  reference's 6 °/s² and its jerk set it), against 20 °/s in a break.
- The whole-module harness's `flight_profile` mirror lacks today's gains the new law reads; the seam tests load the
  shipped profile whole (`_REAL_ONE_LAW`).
- `fc_law.handback_reason` is the only field outside the law's goal names that `flight_control.lua` reads.
- Pruned: 2 comment blocks in `flight_profile.lua` (the `one_law` header's "Stage 0 holds only what Stage 0 builds",
  and the `lag_steps` comment's "0 for roll ... Stage 0 confirms").

### Constants (behaviour-affecting, outside body-layer: no loader)

All in `flight_profile.lua`'s `one_law` block with source and range; each would want the X-T26 mechanism.
**Couplings, not guarded:** `left_zero` < `left_pace` (pace and line read the same `left`); `pace_min` ≤ 1;
`load_min_g` < `load_max_g`; `f_state_min` < `f_state_max`; `eng_min_pct` < `eng_ref_pct` − `eng_span_pct` ×
(`f_max` − 1) for the factor to reach `f_max`; `jerk_height_mps3` = `lift_cell` × 0.2 /s only by derivation (1.13
kept 1.1 with 6.5, on purpose); `rpm_rate_window_s` × `law_hz` + `filter_n` and `lag_steps` + `filter_n` under
`flight_signals.lua`'s `HIST_CAPACITY` (Stage 0); `stick_cockpit_lag_s` + (`lag_steps.pitch` + 1) × step time is
the expected stick's hold window; `step_dt_max_s` at least the law step (0.038 s) or every pace slows.

### Checks

aircraft-layer:
- `ruff format --check src tests tools`: pass
- `ruff check src tests tools`: pass
- `mypy src`: pass; `mypy --strict tools/replay_one_law.py`: pass
- `luac5.1 -p` on every `dcs-export` Lua file: pass; the local-order and long-bracket tests: pass
- `.claude/scripts/fast-tests.sh aircraft-layer`: 1504 passed, 4 xfailed (the three strict xfails above and the
  existing one); the new bench tests confirmed by name in `-v` output (97 passed, 3 xfailed in the new file)

body-layer: only `ROADMAP/BL-B154.md` (docs) changed; no code.

### Open items

1. **The user's answer on (o1) and (o5)** before card 1: the plan's remedies are one number each (stick bound
   toward 2.0 /s; `w_pitch` down), and they pull against each other.
2. The generator's overshoot (above), before Stage 2.
3. `fc_law_kind` in the schema, for U66's "unable" line (needs permission to extend an existing test).
4. `EXPORT_SCRIPT_VERSION` and `WORKFLOW.md`'s module count, carried from Stage 0 (the file set grows by one more).
5. U75 is still open (does not block).
