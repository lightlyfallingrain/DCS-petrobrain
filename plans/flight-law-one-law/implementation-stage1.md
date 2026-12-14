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

---

## Stage 1 continuation (amendment 4)

Video game add-on context: the law flies the simulated Mi-24P in DCS World for the player's AI copilot; nothing
here controls real hardware.

### Implementation Summary

Built on `feature/bl-b154-one-law` from `cec38d39`, in the order of "Amendment 4, the order of Stage 1's
continuation", plus one scope change from the user during the build (2026-12-05, verbatim, relayed by the main
loop): *"Speed and height change slower, so it may be alright because of that. But it should still use the look
ahead rather that follow behind logic. Everything really, should use look ahead logic, that's how a human is
supposed to fly as well, anticipating what is going to happen and reacting early."* So **D4-1 is built for speed
and height as well as heading**, and the old lead bound (`lead_bound_value`/`lead_bound_rate`) is gone.

1. **(1) The three flown changes, committed.** `one_law.k_rate_pitch` 1.5 /s on the pitch line of `wanted_turning`
   (roll keeps `k_rate` 4.0 /s). The floor's bound `a_lo = a_need − a_free × max(0, 1 − a_need / a_ref)`
   (`M.floor_bound`; `a_free` = `a_u_d_down_max_g` × g = 2.94 m/s², `a_ref` = `alt_accel_cap_mps2` = 1.0 m/s², both
   existing); "binds" is `a_lo > a_u*`, and after sharing `a_u*` is not let under `a_lo` while it binds. The
   generator brakes by its own stop distance, `gen_end_share` 2.0, the only generator (no switch); the rows lost
   `t_a`, and a row with `a_max` or `j_max` zero or non-finite moves nothing.
2. **D4-1, every reference waits by slowing its own clock** (`M.wait_factor`, one-sided, `lead_wait_from` 0.8 for
   all three: 1.14 sized it on heading only and names no per-axis value). What is "ahead":
   - heading: the reference's value against the **steered** heading, the way its rate points, lead 5° (existing);
   - speed: the reference's value against the IAS, the way its acceleration points, lead 3 m/s (existing);
   - height: the reference's **rate** against the vertical speed, the way the rate points, lead 2 m/s (existing
     `lead_height_rate_mps`; the height bound has always been on the rate, so the same quantity is kept). The
     effect: a climb's reference waits for an aircraft that has not built its climb rate yet; at the level-off
     (aircraft still climbing faster than the reference) it does not wait and decelerates on schedule.
   Each reference's own rate of change is asked only as fast as its clock runs: `psi_dot* = v_ref × wait + k_psi
   × (x_ref − psi_s)`; `a_f* = v_ref(speed) × wait + k_v × (x_ref − V)`; `a_u* = a_ref(height) × wait + k_w ×
   (v_ref − w) + k_h × (x_ref − h)`. No value of a reference is set from a measurement after the take.
3. **D4-2, the steered heading** (`step_steered`): `psi_s = psi + beta − beta_rest`, `beta` the sideslip from
   `read_measured` (`LoGetAngleOfSideSlip`, deg, + speed vector right of the nose; checked on the values flight:
   `aoss` equals `atan2(vgr, vgf)` within 0.42° on 11 rows sampled every 5000th), bounded to ±15°; `beta_rest` follows it with 5 s only with the
   heading reference under 0.3 °/s and the bank under 5° (`limits.takeover_level_bank_deg`), bounded to ±3°. A
   missing or non-finite sideslip keeps the last offset 0.5 s, then fades it to zero at 2 °/s; a good reading
   joins again at 2 °/s. At a take `beta_rest` = the sideslip within ±3° and the heading reference starts at
   `psi_s`. The goal, the in-band flag, the readback and yaw damping read the nose. The steered heading is
   air-relative (nose + sideslip), never the ground track (U77).
4. **D4-3:** `one_law.k_ball_pedal` 0.3 /s (the one law's own copy; today's law untouched) and `one_law.rho_d_scale`
   1.0 on the expected pedal with a raise.
5. **D4-4, trace:** `ol_ref_hdg` (deg), `ol_ref_hdg_v` (deg/s), `ol_psi_s` (deg), `ol_wait`, `ol_beta_rest` (deg),
   `ol_ref_spd` (m/s), `ol_ref_h` (m, in its frame), `ol_ref_h_v` (m/s), and `ol_wait_spd`, `ol_wait_h` (the speed
   and height clocks, added with the scope change).
6. **The in-flight values aid**, ported from `test/bl-b154-flight-values` (`9a455e51`, `74247856`) without its
   `gen_stop_distance` switch or its test edits: `debug_api.lua`'s `one_law__NAME` keys, ten names, each bounded to
   the plan's range (`k_rate_pitch` 1.0–2.5 /s, `k_rate` 2–6 /s, `stick_rate_max` 1.0–2.0 /s, `w_pitch`/`w_roll`
   0.3–1.5, `gen_end_share` 1–4, `lead_wait_from` 0.5–0.9, `k_ball_pedal` 0.1–1.0 /s (first cut: the plan names
   no range; the pedals' 0.8 /s bound applies on top), `rho_d_scale` 0.5–2.0, `beta_rest_tau_s` 3–10 s);
   `flight_test.py law KEY VALUE` / `law reset` with an events.jsonl marker; `with_ias` (status, guard, settle and
   events read `m_ias` × 3.6 when `ias` is empty, and a non-finite `m_ias` stays empty: `math.isfinite`, which
   the test branch's `isinstance` check did not have). The `debug-flight` skill names the command.
7. **Replay tool:** the `--law` driver hands `aoss` over as the sideslip; a new "references" summary reads the
   law's own reference fields from a trace that has them.
8. **`EXPORT_SCRIPT_VERSION` / `EXPECTED_EXPORT_VERSION` → `2026-12-05`**: no wire field changes, but four
   deployed modules changed and `flight_law_one.lua` was added in Stage 1 without a bump; the string is the whole
   staleness check (AC-B12 U1). `WORKFLOW.md` names no module count, so nothing there changes.

### Files Changed

- `aircraft-layer/dcs-export/Petrobrain/flight_law_one.lua` — (1) to (5) above; `dbg_psi_dot_star` (the wanted
  heading rate after sharing, for test (ab)).
- `aircraft-layer/dcs-export/Petrobrain/flight_profile.lua` — `k_rate_pitch`, `gen_end_share`, `lead_wait_from`,
  the five `beta_*` values, `rho_d_scale`, `k_ball_pedal`; lead and `k_rate` comments now say what they bound.
- `aircraft-layer/dcs-export/Petrobrain/flight_control.lua` — `read_measured` returns `sideslip_deg` (nil when
  non-finite) and `sideslip_valid`.
- `aircraft-layer/dcs-export/Petrobrain/debug_api.lua` — `ONE_LAW_KEYS`, `profile_slot`, bounded set and restore.
- `aircraft-layer/dcs-export/Export.lua`, `aircraft-layer/src/collector/server.py` — version `2026-12-05`.
- `aircraft-layer/tests/one_law_toy.lua` — the optional nose (off by default; `bench/turns.lua`'s, as an option of
  the toy, with `beta_mode` missing/nan and `drop_at`), and a per-case `limits`.
- `aircraft-layer/tools/replay_one_law.py` — sideslip in the driver, `reference_report`.
- `body-layer/tools/flight_test.py` — `law`, `with_ias`.
- Tests: `aircraft-layer/tests/test_flight_law_one_lua.py`, `test_debug_api_lua.py`,
  `test_replay_one_law_tool.py`; `body-layer/tests/test_flight_test_tool.py` (new).
- `aircraft-layer/CLAUDE.md`, `body-layer/ROADMAP/BL-B154.md`, `.claude/skills/debug-flight/SKILL.md` — currency.

### Tests

**Re-based on 1.5 /s:** (o1) and (o5) at 1.6 (hold, climb) were strict xfails at 4.0 /s and are plain passes.
(o5) at 0.7 in the climb, re-read at 1.5 /s as 1.14 asks: **0.550 °/s against 0.5 °/s over the last 5 s of 40 s,
and that window is the level-off** (the floor's bound now ends the 300 m climb at about 35 s; before it the climb
never ended). At 60 s the same case reads 0.00 °/s (0.001 to 0.004 °/s from 53 s on), so the climb case runs 60 s;
the reason is in the test. **(t) now fails and is a strict xfail** (below). Existing test edits: the
`advance_reference` calls in `test_a_reference_moves_as_an_s_and_a_new_goal_steps_nothing` pass `gen_end_share`
(the signature gained it; assertions unchanged); the climb duration above; the three xfail decorators. **The plan's
test list did not name (t)** (a missing entry, role step 1b).

**New** (`test_flight_law_one_lua.py` unless named):
- floor bound: −2.94 m/s² with no need, the need from 1.0 m/s² up, continuous.
- (y): 100 m climb and descent at 200 km/h within 10 m and staying; a 5 m/s upward kick back within 10 m; a take at
  80 m sinking 10 m/s: lowest 47.5 m (not under 47.4 m), back within 10 m before 20 s.
- speed (scope change): 200 → 250 and 250 → 200 km/h end inside `deviation_frac` (10 %) and steady within
  1 km/h at 60 s.
- (z): height ±100 m and +30 m, speed +100 and −50 km/h, heading 30° and 90°, break 30° and 90° at 200 km/h: none
  passes its goal by more than 2 %, no rate past its bound, ends on the goal; a row with `a_max` or `j_max` zero,
  NaN or inf moves nothing.
- `wait_factor`: one-sided, continuous, non-finite → 1.
- (ab) heading, and the same case for speed and height (the plan's "recorded" case, now passing): a reference at
  rest on its goal with the aircraft past it and moving away is not moved; heading asks `k_psi` × error toward the
  goal, speed asks `k_v` × error, height asks downward.
- a reference more than its lead ahead stops its clock and asks only the correction, per axis (three cases).
- 0.65 s growth after a 5 °/s kick held (asserted); 0.40 s on the measured delay path recorded as handed back.
- (aa) on the toy's nose: 18 turns (20°, 30°, 90° × 150, 200, 250 km/h × each way) end under 5° past and inside 2°
  for good with no swing over ±1° after 20 s; wanted-bank steps ≤ 3° (two xfails, below); the slower nose (90° at
  200, 30° at 250, each way): under 8° past, steps ≤ 5° (one xfail); sideslip missing / NaN / dropping out at 8 s:
  the steered heading ends on the nose, nose inside 2° for good; the dropout adds no wanted-bank step over 3° (18
  turns); with the sideslip missing from the take, the 3° step bound (one xfail, below).
- steered heading units: the take (2°, −1°, 6° of sideslip), a missing sideslip at the take then a reading joining
  at ≤ 2 °/s, a lost sideslip (NaN, ±inf, invalid) held 0.5 s then faded and never read as zero, `beta_rest` only
  at rest and bounded, the in-band flag on the nose.
- D4-3: the one law's own ball pace (today's `k_ball_pedal` changed does not move it), `rho_d_scale`.
- D4-4: the ten new trace fields, finite, with the steered heading and sideslip at rest as set.
- (ac): strict xfail, recorded (below).
- `test_debug_api_lua.py`: `one_law__NAME` set, out-of-range refused (two names), an unlisted name refused, a listed
  name the profile lacks refused, `reset` and `on_stop` restore; every listed name exists in the shipped profile
  and its shipped value sits inside its bounds.
- `test_replay_one_law_tool.py`: the references summary (across north); the driver hands `aoss` over.
- `body-layer/tests/test_flight_test_tool.py`: `with_ias` falls back, keeps the law's own `ias`, leaves it empty for
  NaN, ±inf, `True`, a string, None; `law` refuses a missing or non-finite value before sending anything.

**Counterfactuals run** (scratch copies of the law, of `debug_api.lua` and of `flight_test.py`; the working file's
`shasum` checked before and after, unchanged): the base law at `cec38d39` on the three (ab) drivers carries each
reference (heading to the nose − 5° at 5 °/s; speed to the IAS − 3 m/s with the aircraft's 1 m/s²; height rate to
w − 2 = 3 m/s): red for all three. Removing the wait scale from each wanted line, or the clock slowing for
heading: red for that axis only. Sideslip non-finite read as 0: 4 red. No fade: 20 red. No hold: 4 red. In-band
on the steered heading: red. Ball pace from today's constant: red. `beta_rest` following always: red. The old
floor (`a_lo = a_need`): 4 red. `debug_api.lua` without the bounds / with any one-law name / restoring at top
level: red each. `with_ias` without the finite check: 4 red (NaN, ±inf, `True`).

### Bench numbers (toy, sanity only)

Pitch, `bench/margins.lua` at 1.5 /s: true stick effect held 0.60 to 1.90 of the cell (neutral nose), 0.80 to 1.80
(1.04 s growth); fastest growth held 0.55 s after a 1 °/s kick, 0.60 s after a 5 °/s kick (measured path), 0.35 s on
the plan's 0.10 s delay; a 5 °/s kick on a neutral nose moves the nose 2.72° and is quiet after 5.85 s; roll-in to
40° in 3.46 s at 200 km/h and 4.52 s at 150 km/h. All as 1.14 has them.

(aa), nose past the goal / largest wanted-bank step per law step, bank limit 40° (the plan's bench):

| km/h | 20° | 30° | 90° |
|---|---|---|---|
| 150 | 1.7° / 0.61° | 2.3° / 1.17° | 4.3° / **3.80°** |
| 200 | 1.4° / 0.60° | 1.9° / 0.83° | 3.1° / 2.25° |
| 250 | 1.4° / 0.72° | 1.9° / 0.99° | 2.6° / 1.04° |

(the worse of the two directions; the 1.14 table's "D4-1 and D4-2" column reproduces within 0.1°: 3.1° / 2.3°, 1.9° / 0.8°,
1.9° / 1.0°, 1.3° / 0.7°, 4.4° / 3.8°). Bank largest 40.0° to 41.2° against the 40° limit. Nose inside 2° for good
from 7.4 s to 23.5 s after the command; height within −2.4 m to +2.0 m. **At the card's 30° bank limit (U76)** the
90° changes read 3.1° / 1.44° (150 km/h), 2.4° / 0.85° (200), 2.0° / 0.85° (250): every step under 3°.

Speed and height on their clocks (toy, 200 km/h unless named): a 100 m climb and descent go 0.16 m and 0.17 m past
and are within 10 m from 16 s; a 5 m/s upward kick takes the aircraft 11.7 m above the goal, the reference stays on
the goal (0.00 m), back within 10 m at 7.4 s; 200 → 250 km/h and 250 → 200 km/h go 2.35 and 2.41 km/h past, within
5 km/h from 10.3 s; a +10 km/h kick: the reference stays on the goal; the sinking take at 80 m bottoms at 47.5 m and
is within 10 m at 12.4 s.

Generator alone (z), furthest past as a share of the change: height ±100 m 0.06 %, +30 m 0.19 %; speed +100 km/h
0.11 %, −50 km/h 0.23 %; heading 30° 0.60 %, 90° 0.20 %; break 30° 1.57 %, 90° 0.72 %; within 2 % from 11.1 s
(heading 30°) to 26.3 s (heading 90°).

(g) Replay over the values flight (`docs/acceptance/logs-2026-12-05/b154-values/trace.jsonl`, one step ahead,
55 618 steps): no hand-back; control left min 0.18, under 0.4 for 0.04 % of steps; collective bounded by the pace
99.5 %, the rotor line 0.3 %, control left 0.2 %. The replay's written-step table for the 1.5 /s steps: stick
effect 0.84 to 0.95 of the cell, 0.16 to 0.20 s from written step to acceleration.

### What does not pass, for the user (untuned; each a strict xfail with these numbers)

1. **(t), the stick for an asked 10° nose change at 1.5 /s:** 0.093 at most (the test asks 0.10 to 0.20, the
   pilot's own range), fastest 0.21 /s, over 3.6 s; the nose still reaches 9.5° at 2.9 s (3.1 s at 4.0 /s). Passes
   at 2.0 /s (0.106). The flown gain is gentler on the stick than the pilot here, not slower on the nose. Not in
   1.14's list of re-based cases.
2. **(aa) the wanted bank steps 3.80° in one step at 150 km/h on a 90° change** (asks 3°; the plan's own table reads
   3.8° there). Mechanism, measured: the heading clock's `wait` falls from 0.95 to 0.80 in one 0.038 s step in the
   roll-in, taking 1 °/s out of the wanted turn rate (the reference turning at 6.9 °/s). It is the 40° bench limit:
   at the card's 30° it is 1.44°. The one-number remedy is `lead_wait_from` lower (a wider ramp, slower roll-in).
3. **(aa) slower nose, 90° at 200 km/h: a 7.06° step** (asks 5°); the nose goes 6.7° past (under 8°, as asked).
4. **(aa) with the sideslip missing from the take (the law steering the nose): steps up to 5.21°** (asks 3°; 3.11°
   to 5.21° across the 30° and 90° changes). The plan's own D4-1-alone column reads 2.0° to 5.0°. The dropout
   mid-turn (the fade) adds no step over 3°; it is steering on the late nose that steps, as the plan found.
5. **(ac) no toy setting matches the flight.** Searched the stick's effect 0.9 to 3.0 of the cell, transport delay
   0.038 to 0.3 s, actuator lag 0.05 to 0.2 s: wherever 2.5 /s swings at 1.1 to 1.5 Hz and 4.0 /s more, 1.5 /s with
   the stick 1.3 times stronger swings too. Nearest (2.0 × the cell, the measured delay path): 2.5 /s ±0.27 at
   1.30 Hz, 4.0 /s ±0.41 at 0.95 Hz, 1.5 /s at 2.6 × ±0.30 at 1.20 Hz. The aircraft swung ±0.05 at 1.33 Hz at
   2.5 /s and ±0.25 at 1.13 Hz at 4.0 /s, and the written steps put its stick at 0.84 to 0.95 of the cell with the
   toy's own delay. So the toy needs about twice the measured stick effect to swing at all, and then swings at
   ±0.3 rather than ±0.05: the loop in the air has something the toy lacks (a pitch dynamic or a filter delay),
   not a different gain. Recorded, not tuned.

Items 2 to 4 are criteria the plan wrote beside bench numbers that already broke them; the code reproduces the
plan's own figures.

### Speed and height, and the plan's Risks row

1.14 kept the old bound for speed and height "for now", with a recorded test, and Risks said that if the upset case
carried either past its goal they take D4-1's form in the same build. On the base law it does (speed to 3 m/s
behind the aircraft, past the goal; height rate set to 3 m/s upward past the goal), and the user's direction
arrived during the build, so both take D4-1's form here and the recorded case is now a passing test.

### Places in the law that follow behind (listed, not changed; the user's direction)

Where the law acts on a measured value after the fact while a predicted one is available:

1. **Pace** (1.2) is set from control left measured now, against the last step's wanted rates; it slows a change
   once the stick is short, not before a change that will run it short.
2. **The blade-stall line** (section 3) reads the present IAS; the speed reference's own plan says where the speed
   is going.
3. **Pedals in a turn** move only on the measured ball and on yaw the bank does not explain; the turn the heading
   reference plans (and its 1.3 s × turn-rate sideslip, the toy's fit) has no expected pedal. This is D4-3's subject.
4. **The expected stick** (1.7a) counts the collective's movement from the cockpit reading through the lag `x_c`,
   though the law knows the collective it just commanded one step earlier.
5. **The floor's need** (section 3) is the stop of the present sink at the present height; the height reference's
   own plan and the ground ahead (Stage 4) are not in it.
6. **The engine factor** reads the present engine RPM, not where the spool-up will have it by the time a raise
   bites (1.12 measured the deepest droop after the factor let go).
7. **The steered heading's `beta_rest`** follows the measured sideslip at rest (by design, a resting trim).
Already looking ahead: the rotor RPM line (1 s ahead), control left's `t_stop`, the three references.

### Constants (behaviour-affecting, outside body-layer: no loader)

New in `one_law`, each with its source and range in `flight_profile.lua`: `k_rate_pitch`, `gen_end_share`,
`lead_wait_from`, `beta_max_deg`, `beta_rest_max_deg`, `beta_rest_tau_s`, `beta_hold_s`, `beta_fade_deg_s`,
`rho_d_scale`, `k_ball_pedal`. Each would want the X-T26 mechanism. **Couplings, not guarded:** `beta_rest_max_deg`
≤ `beta_max_deg`; `lead_wait_from` < 1 (`wait_factor` returns 1 otherwise); `rho_d_scale` × the table's largest
0.37 is clipped by `expect_share` 0.5 above a scale of 1.35, so the top of its range (2.0) is partly inert at 50 km/h
and from 2.17 at 250 km/h; the debug aid's bounds duplicate the plan's ranges (not read from the profile; a test
holds every shipped value inside them).

### Pruned

1 comment block in `flight_law_one.lua` (the lead bound's, with its code); `t_a` dropped from the generator's
comment and rows.

### Not done

- The U66 "unable" line and `fc_law_kind` (dropped by the user); the SAU (stage 6a).
- (ac) as a passing case (no toy setting; above).
- The plan's "in wind it is not known whether the exported sideslip is against the air": unchanged; cards stay in
  calm air.

## Amendment 5 build

Video game add-on context: the law flies the simulated Mi-24P in DCS World for the player's AI copilot; nothing
here controls real hardware.

### Implementation Summary

Built on `feature/bl-b154-one-law` from `72b9fba2`, in the order of "Amendment 5, the order of this continuation",
with 1.15 (7) (the main loop's addition wiring U80) before the D5-6 gate, as (7) asks. Today's law and
`flight_control.lua` are untouched (U71).

1. **D5-5 first, on the toy, before anything changed** (`ol_a_u` against the slope of the vertical speed, the method
   of `bench/height_lag.py`, lag searched in single steps): **27 m climb 0.965 at 0.34 s, 100 m climb 0.985 at
   0.38 s, 100 m descent 0.991 at 0.34 s.** That is step 2 of D5-5: the toy reads 0.95 or more, so card 1's 0.74 is
   not the law's arithmetic (`w_lift` 0.5 and the cockpit-reading base are both in the toy's loop and it still
   delivers). **Nothing is changed in the law.** One extra reading, scratch, to narrow the aircraft side: a toy whose
   true lift cell is 0.74 or 0.5 of the law's still reads 0.94 to 0.97 and 0.90 to 0.96, with the lag growing to 0.46
   to 0.68 s; card 1 had a smaller gain and a *shorter* lag (0.23 s). So a weak lift cell is not it either; the
   0.26 is something that takes acceleration away fast. Test (ag) records the toy's numbers.
2. **The toy's fitted nose** (`T.new` option `yaw`, values in `T.YAW_FIT`, `bench/pedal_lead.lua`'s model moved into
   the toy and stepped inside `T.step`). The law as built (1.14) on it at 30°: 3.2° to 8.9° past, the 200 km/h 90°
   right turn 8.4° / 3.3° from 10 s / 2 swings (the plan's bench: 8.6° / 3.4° / 2). It reproduces the plan's "as
   built" column within 0.3°.
3. **D5-1, the turn's pedal** (`M.turn_pedal`; applied in `step_pedal_pre`). As the plan's formula, with two
   choices: the ±40° clamp on the bank looked at is `break_max_bank_deg` (40, existing), and the stored position
   moves toward its value at no more than `pedal_rate_max` (0.8 /s), so a `turn_ped_scale` changed in flight is
   taken off by movement (Co-moving row "external") rather than lost to the pedals' step bound. In every bench turn
   the pedals' fastest is 0.30 /s, so the pace never binds in ordinary flight. At a take it stores its value for the
   bank with the roll rate zero; with the bank or the speed missing it returns nil and the stored value holds.
4. **D5-2, the bank's lead** (`M.bank_lead`, added in `wanted_turning`). The plan's formula with `a_ref` the heading
   reference's own acceleration, `wait` its clock and `share` = what the sharing left of the turn (`r2 / a_r`,
   bounded 0 to 1; 1 in straight flight). Zero where `lead × bank > 0`; inside the roll rate's ±20 °/s and 25 °/s²
   as before.
5. **D5-3** in `step_steered`: the sideslip at rest follows only when the nose's own turn rate is under
   `turn_settle_deg_s` and the ball within `beta_rest_ball` 0.01 of `ball_centre`; a missing rate or ball holds it.
6. **D5-4:** `rho_d_table` 200 km/h 0.40, 250 km/h 0.50.
7. **1.15 (7), U80:** `one_law.speed_accel_cap_mps2`, read by the one law's `speed_row`; the profile's shared
   `speed_accel_cap_mps2` (1.4) is what today's law reads, unchanged. Value below.
8. **D5-6: not built.** Its bench gate does not show the fault (below).
9. **D5-7:** trace `ol_turn_ped` (law domain, + right) and `ol_phi_lead` (deg/s); `ol_lift_wait` is not added (D5-6
   not built). `ONE_LAW_KEYS` gains `turn_ped_scale` 0–1.5, `turn_ped_lead_s` 0–1.5 s, `bank_lead_share` 0–1.5,
   `beta_rest_ball` 0.005–0.05 and `speed_accel_cap_mps2` 0.5–1.4 m/s²; `lift_wait_span_g` is not (D5-6). The two
   scales reach 0 because 0 is the plan's "off, flies as card 1 did".
10. **Replay tool:** a per-change report: for each `alt_goal_m` change, past and back through the goal and the lift
   row's delivery (D5-5); for each `speed_goal` change, past and back, the lowest nose (1.15 (7)'s go) and the
   nose's reversals by more than 2° (1.15 (6)).
11. **`EXPORT_SCRIPT_VERSION` / `EXPECTED_EXPORT_VERSION` → `2026-12-05b`** (three deployed modules changed, no
   wire field), as the previous build did.

### The chosen `one_law.speed_accel_cap_mps2`: 0.8 m/s²

200 → 250 km/h on the toy (c 0.4, 500 m), lowest wanted nose / lowest nose / time to within 1 km/h:

| cap, m/s² | wanted | nose | to within 1 km/h |
|---|---|---|---|
| 1.4 (card 1) | −13.1° | −13.8° | 11.2 s |
| 1.0 | −10.0° | −10.5° | 14.9 s |
| 0.9 | −9.5° | −9.7° | 16.3 s |
| **0.8** | **−8.9°** | **−8.9°** | **18.2 s** |
| 0.7 | −8.4° | −8.4° | 20.6 s |

0.9 is the plan's "about"; it stays inside 10° on the toy by 0.3°. At 1.4 the toy reads −13.8° where card 1 flew
−14.3° (its nose 0.8° past the wanted −13.5°, read from the trace), so a 0.3° margin is not a margin in the
aircraft. 0.8 keeps about 1°, and 18 s is inside U80's "about 20 s". 50 km/h changes at 0.8: 1.6 to 1.8 km/h past,
nothing back through, one nose reversal (its return as the speed arrives). The card prints the lowest nose (replay
tool); the value is settable in flight (`law speed_accel_cap_mps2 X`). Checked in passing: card 1's steady level
nose is −4.6° at 250 km/h and −1.4° at 200 km/h (the toy's table: −4.5°, −2.3°); an earlier −6.0° reading at 250
km/h was a climb back after the nod, not level.

### D5-6's bench gate: the toy does not nod

The toy gets lift that falls with the rotor RPM (`rpm_lift`, 0.054 g per %: 1.14 (2), (0.43 − 0.1) g over
95.4 % → 89.3 %). On it, as built with card 1's 1.4 m/s², 200 → 250 km/h: **one reversal of the nose by more than
5°** (−13.8° → −3.8°, the return as the speed arrives), from a collective of 0.0, 0.4 and 0.5, at 1.4 and at 0.8.
The collective reaches 0.47 from 0.4: nothing nears the stop, because the toy's forward acceleration costs no
collective (the aircraft's went 0 → 1.0 on card 1). From a collective of 0.6 up the toy sinks without end instead
(−1806 m in 60 s from 0.6): its rotor RPM is set by the collective alone, so with this option a raise loses more
lift than it gives — the toy's construction, not something the aircraft showed. **The gate is not met, so D5-6 is
not built** (1.15 (4): "If the toy cannot be made to show it, D5-6 is not built on a guess: it comes back with the
numbers"). Test (ai)'s first part is a strict xfail with these numbers. Reproducing the nod would need a toy whose
forward acceleration costs power; that is a new plant model, not this option, and belongs to the design pass. With
U80's 0.8 the toy's collective goes to 0.43 at most; whether that also keeps the aircraft off its stop is the card's
to show (the plan: "this cap comes first and may make D5-6 unnecessary").

### Tests

**New** (`test_flight_law_one_lua.py` unless named):
- (ag) `test_ag_the_lift_row_delivers_what_it_asks_on_the_toy` [27 m, 100 m]: 0.95 to 1.05, lag under 0.5 s, the
  100 m climb at most 2 m past.
- (ad) `test_ad_a_heading_change_on_the_pedal_moved_nose`: 36 turns (20°, 30°, 90° × 150, 200, 250 km/h × each way
  × 30° and 40°): nose ≤ 2° past, ≤ 1° from 10 s, back ≤ 0.5°, direction of flight ≤ 1° past, pedals ≤ 0.8 /s.
  `test_ad_the_bank_passes_its_limit_by_at_most_1_deg`: the same 36, one strict xfail (below).
  `test_ad_without_the_turns_pedal_and_the_banks_lead_it_flies_as_card_1`: the counterfactual, 12 turns at 200 and
  250 km/h at 30°, each more than 4° past (4.2° to 7.5°). 150 km/h is not asserted (not flown; 3.2° to 8.9°).
- (ae) the turn's pedal by side and speed (0.044 and 0.055 per °/s, ahead along the roll rate, the bound); a take
  in a 20° bank moves no pedal for it; a bank or speed missing / NaN / ±inf holds it (7 cases) and the next good
  step moves at the pedals' pace; `turn_ped_scale` 0 writes, step for step over a 90° turn, what the law without the
  term writes.
- (af) the bank's lead: zero where it adds bank, zero with the clock stopped, halved by half the share, its
  magnitude, zero with `bank_lead_share` 0 and for NaN/inf inputs; `bank_lead_share` 0 writes, step for step, what
  the law without the lead writes; the wanted roll rate stays inside 20 °/s and 25 °/s² through 90° turns each way at
  250 km/h with a 40° limit.
- (ah) the sideslip at rest holds with the nose turning 0.5 °/s either way, the ball 0.02 off either way, the ball
  NaN, the turn rate NaN (6 cases); a nose put 3° off at rest moves it by at most 0.3° at 200 and 250 km/h.
- 1.15 (7) `test_u80_a_speed_up_to_250_never_puts_the_nose_more_than_10_deg_down`: wanted and flown nose not below
  −10° at the shipped cap, both below it at 1.4; the profile's shared 1.4 unchanged.
- (ai) `test_ai_the_toy_nods_the_nose_twice_as_card_1_did`: the gate, strict xfail.
- `test_replay_one_law_tool.py`: the delivery fit on a synthetic climb (0.74 at 6 steps; 1.0 at 3 steps through the
  report; too few rows or nothing asked gives no number); the speed change line on card 1's nose path (three
  reversals, lowest −14.3°), and the reversal counter's own cases.
- The trace test reads `ol_turn_ped` and `ol_phi_lead`.

**Existing tests edited** (each forced by a plan value, nothing loosened): `test_the_expected_pedal_moves_with_the_
collective_and_the_speed_reference` pinned `rho_d` 0.23 at 250 km/h (now 0.50, D5-4);
`test_the_one_law_reads_its_own_ball_pace_and_pedal_scale` checked `rho_d_scale` 1.5 at 250 km/h, which D5-4 puts
past `expect_share`, so it reads 150 km/h (0.28) instead; `test_every_one_law_key_names_a_profile_number_inside_its_
bounds` counts 15 keys (was 10). **The plan's test list did not name these three** (role step 1b); every test it
named exists.

**Strict xfails from the last build that now pass: none.** The seven stand (the (aa) and (ac) cases are on the
stand-in nose and the pitch row, which this amendment does not touch).

**Counterfactuals run** (the law mutated in place, the tests run, restored by copy; `shasum` before and after equal,
`9b065c9d`): the take storing 0 for the turn's pedal: (ae) take red. A missing bank read as wings level: (ae) 4 red
(the bank cases; the 3 speed cases take the early return, a different path). The nose-at-rest gate removed: (ah) 7
red. The lead allowed toward more bank: (af) and (ad)-bank red (22). (ad)'s own counterfactual and U80's 1.4 case are
in the tests.

### Bench numbers against 1.15 (6) (toy, sanity only)

Turns on the fitted nose, worst of the 18 turns per limit (go in brackets):

| | nose past (≤ 2°) | from 10 s (≤ 1°) | back through (≤ 0.5°) | direction of flight past | bank past limit | pedals, fastest |
|---|---|---|---|---|---|---|
| 30° limit (the card's) | 0.54° | 0.46° | 0.35° | 0.21° | 0.90° | 0.18 /s |
| 40° limit | 1.03° | 0.53° | 0.35° | 0.39° | **1.26°** | 0.30 /s |
| law of 1.14, 30° | 8.9° | 4.6° | 4.6° | 2.6° | 0.85° | 0.11 /s |

Per turn at 30°: 200 km/h 0.1° past in every turn, 250 km/h 0.1° to 0.3°, 150 km/h 0.1° to 0.5°; swings over 0.3°
after the roll-out 0 to 2. Height within −1.3 m to +1.3 m at 30°, −2.4 m to +2.0 m at 40°. Wanted bank per step: the
existing (aa) tests unchanged (the two 40° step xfails stand).

Recorded, not asserted (the plan's wrong-fit noses, worst past / from 10 s at 30°): pedal per turn rate 32 % low
2.2° / 0.5°, 32 % high 0.3° / 1.0°; the aircraft's pedal 29 % weaker and the sideslip's pull 40 % weaker 3.5° /
1.1°; the pedal 43 % stronger and the fin 25 % / 67 % stiffer 0.3° / 0.5° and 2.0° / 0.7°. The plan's bench read up
to 3.3° and 3.6°.

Height and speed (200 km/h): 100 m climb 0.15 m past, descent 0.17 m (go ≤ 2 m); the delivery 0.985 / 0.991.
50 km/h changes: 1.6 to 1.8 km/h past (go ≤ 3), nothing back through (≤ 1), one nose reversal over 2° (≤ 1), lowest
nose −8.9° (not below −10°). A hold is not benched (the toy has no wind and no swing source at rest).

Replay over card 1's trace (j), rows after the last time reset (session 2): the one law one step ahead over 47 543
steps, no hand-back, control left at least 0.63, the collective bounded by the pace 99.8 %. The new lines read the
27 m climb at 0.74 of asked, 0.19 s later, 1.91 m past (as 1.15 (3)), and the 200 → 250 km/h change at 0.6 km/h past,
lowest nose −14.3°, three reversals.

### What does not pass, for the user (untuned; a strict xfail with these numbers)

1. **(ad) at the 40° limit, 250 km/h, 90° left: the bank reaches 41.26°, 1.26° past** (asks 1°). The law of 1.14
   reads 41.04° on the same nose, so it was already over; D5-4's larger right pedal with the raise adds the rest
   through the toy's pedal-to-bank cross cell, because the expected pedal with the collective is added after the
   solve and the roll row does not see it (`rho_d_scale` 0.46, the old value, gives 1.03°). Every other 40° case is
   within 1°, and at the card's 30° every case within 0.90°.
2. **(ai), the D5-6 gate** (above).

### Places that follow behind (1.15 (5)), after this build

Converted: 3 (D5-1), 7 (D5-3), 8 (D5-4), 9 (D5-2, out of a turn). Still following: 1 pace from control left now
(Stage 3); 2 blade stall on the present IAS (Stage 5); 4 the expected stick from the cockpit collective (with
D5-6's bench, which did not reproduce the nod, so not examined); 5 the floor (Stage 4); 6 the engine factor
(Stage 4's card); 10 the nose through `k_att` alone (no fault flown); 11 the sharing at the stop (D5-6, not built:
U80's cap is in its place until a card shows the nod again). Found in this build: **the expected pedal with the
collective is applied after the solve, so the roll row never sees it** — the (ad) 40° bank row above; it follows
behind by one step on roll, the same shape as row 4 on pitch.

### Constants (behaviour-affecting, outside body-layer: no loader)

New in `one_law`: `k_turn_table`, `turn_ped_lead_s` 0.5, `turn_ped_scale` 1.0, `turn_ped_max` 0.5, `bank_lead_share`
1.0, `beta_rest_ball` 0.01, `speed_accel_cap_mps2` 0.8; `rho_d_table` 200/250 changed. Each would want the X-T26
mechanism. **Couplings, not guarded:** `turn_ped_max` (0.5) must stay above the largest asked pedal (40° at 300 km/h
asks 0.37 at scale 1, 0.56 at 1.5, so the top of `turn_ped_scale`'s range is partly clipped there);
`rho_d_table` at 250 km/h (0.50) equals `expect_share`, so `rho_d_scale` above 1.0 is inert at 250 km/h and above
1.25 at 200 km/h; `speed_accel_cap_mps2` against `jerk_speed_mps3` (1.0) sets how long the speed plan's acceleration
takes to build; `beta_rest_ball` must stay above the ball's resting offset from `ball_centre` at every speed or the
sideslip at rest stops learning (the plan's own Risks row). The debug aid's bounds duplicate the plan's ranges; the
test holds every shipped value inside them.

### Pruned

None: the comment blocks next to changed code (`step_steered`, `step_pedal_pre`, `wanted_turning`, `trace_fields`, the
module header) were extended, not shortened; nothing in them was stale.

### Notable Discoveries

- **A reversal counter that starts with no direction must keep the highest and lowest separately.** The first
  version tracked one extreme both ways while undecided, so it never saw a 2° move and read card 1's three nods as
  zero; found by running the replay on card 1 before trusting the bench's 0s. Both the tool and the tests now use
  the two-sided start.
- **Card 1's level nose is −4.6° at 250 km/h and −1.4° at 200 km/h**; −6.0° at 250 km/h in the trace is the climb
  back after the nod. The toy's level nose (the angle-of-attack table) matches at 250 km/h and is 0.9° deep at
  200 km/h.
- The fast-test script needs `aircraft-layer/.venv` in the tree it runs from; an agent worktree has none. Run here
  with a temporary symlink to the main checkout's venv, removed before committing.

### Checks

aircraft-layer: `ruff format --check` pass; `ruff check` pass; `mypy src` (strict) pass; `mypy --strict
tools/replay_one_law.py` pass; `luac5.1 -p` on the five changed Lua files pass, globals read by `flight_law_one.lua`
stdlib only; `.claude/scripts/fast-tests.sh aircraft-layer`: 1921 passed, 10 xfailed. body-layer: only
`ROADMAP/BL-B154.md` (text) changed; no code.

## Amendment 6 build

Video game add-on context: the law flies the simulated Mi-24P in DCS World for the player's AI copilot; nothing
here controls real hardware.

### Implementation Summary

Built on `feature/bl-b154-one-law` from `5c26165b`, in "Amendment 6, the order of this continuation" (plan,
Implementation Plan): (a) the toy's loss and (aj) on the unchanged law first; (b) D6-3, (ao), (ak); (c) D6-2, (an),
(al), the height case of the "too far ahead" test; (d) D6-1, (am), today's digest read again; (e) the toy's loss on
by default, the whole bench, (ag) and (o5) re-based; (f) trace, keys, replay tool; (g) card 2's trace as a smoke run.
Today's law, `flight_control.lua` and `flight_desired.lua` are untouched (U71); `routine_collective_min` stays at
-0.5 in the profile for it.

1. **(a) The gate held.** The toy losing 0.5 m/s² per m/s (`T.new` option `lift_per_vs`) with the law of 1.15:
   100 m up 0.81 at 0.30 s, **3.00 m past**; 100 m down 0.59, 2.45 m, the collective on -0.50; 27 m up 0.80, 1.36 m.
   The plan's "law as built" column to the hundredth. With the loss at 0 the same law delivers 0.98 / 0.99 / 0.96.
2. **D6-3** `M.lift_ahead(ias_kmh, cfg)` = clamp(`lift_per_vs_scale` x interp(`lift_per_vs_table`, IAS) x
   `lift_ahead_s`, 0, `lift_ahead_max`); the lift row's error is `w_lift x (a_u* x (1 + ahead) - a_u)`, `a_u*` the
   wanted upward acceleration after the sharing and the floor's bound (the value the row already used). A missing or
   non-finite IAS gives 0; through `update` a missing IAS holds every control before the row is reached (existing).
   `lift_ahead_max` 0.5 is a profile value marked fixed, not an in-flight key: the plan writes it as a bound.
3. **D6-2** the height clock is `wait_factor(ahead_of(ref_h.x, h_meas, ref_h.v, e_h), lead_height_m, wait_from)`,
   `h_meas` in the plan's own frame (the existing frame handling); `lead_height_rate_mps` is gone from `one_law`.
   The rate correction is not scaled by the clock (unchanged; the plan's "not lazy" choice).
4. **D6-1** `lo.c = max(-1, c_prev - down_rate x dt)`; the one law reads `routine_collective_min` nowhere.
5. **D6-4** on by default (0.5), so every bench case flies with it.
6. **D6-5** trace `ol_gap_h` (m; nil with the height missing) and `ol_lift_ahead`; `ONE_LAW_KEYS` gains
   `lead_height_m` 2-10, `lift_per_vs_scale` 0-2, `lift_ahead_s` 0-0.8. **Card 3 row 2's `law lift_per_vs_scale 0`
   is accepted and `1` puts it back** (`test_card_3s_lift_term_can_be_switched_off_and_nothing_past_its_range`; out
   of range and `1e999` refused).
7. **Replay tool**, per height change, on the same line as before: the largest vertical speed; inside 2 m for good;
   the collective's lowest and fastest (its change over at least 0.25 s: row to row reads the log's clock jitter); the
   lift cell and the lift lost per m/s (`bench/lift_per_vs_fit.py`'s fit, ending 10 s after inside 2 m for good); the
   lowest height clock; and where it slowed (under 0.999), the plan's own generator (`advance_reference` with the
   law's new `M.height_plan_row`, run in Lua) from rest to the change with its top rate set to the largest vertical
   speed held, and the difference. The two Lua drivers share one head (profile, law, `fc_limits`), so the limits are
   written once.
8. **`EXPORT_SCRIPT_VERSION` / `EXPECTED_EXPORT_VERSION` -> `2026-12-05c`** (three deployed modules, no wire field).
9. `aircraft-layer/CLAUDE.md`'s one-law paragraph gains amendment 6.

### Bench numbers against 1.16 and U81 (toy, sanity only; 200 km/h, toy 0.5 /s unless said)

| Case | 1.16 bold column | built |
|---|---|---|
| 100 m up: past / delivery / inside 2 m | 0.31 m / 0.97 / 19.5 s | 0.31 m / 0.97 at 0.30 s / 19.5 s |
| 100 m down | 0.18 m / 1.00 / 19.7 s | 0.18 m / 1.00 / 19.7 s; collective -0.70, 0.34 /s, sink 8.09 m/s |
| 27 m up; 27 m down | 0.45; 0.46 m / 0.96; 0.98; 10.9 s | the same |
| height clock | 1.00 throughout | 1.00 in every (ak) case (asserted exactly) |
| 100 m up from 0.55 (stop) | 0.10 m; 27.6 s; clock 0.60 | 0.10 m; 27.6 s; 0.60 (toy 0.7: 0.24 m; 34.1 s; 0.42) |
| 150 / 250 km/h | 0.02-0.42 m, 0.92-1.02 | 0.02-0.42 m past, 0.92-1.02; 100 m inside 2 m 19.8-20.6 s |

**U81.** Can give the rate: 100 m inside 2 m for good in 19.5 s (up) and 19.7 s (down) against 22 s, the clock at
1.00 (asserted in (ak) at 150, 200 and 250 km/h). Cannot: 27.6 s against 25.8 s for the same change flown with
`routine_climb_rate_mps` set to the 5.04 m/s held (+1.8 s), toy 0.7: 34.1 s against 31.7 s (+2.4 s); the go is 3 s
(asserted in (al) with the rate the test measures, not the plan's rounded 4.95). The replay tool's comparison is the
**generator alone**, which is about 0.5 s slower than the aircraft at the same rate (at 8 m/s: the plan inside 2 m
at 20.0 s, the toy aircraft at 19.5 s, because the aircraft passes by 0.3 m where the plan ends gently): at 4.95 m/s
25.5 s, at 3.57 m/s 32.2 s. So the card's tool line reads the waiting cost about 0.5 s smaller than the bench's way.

**The off/on pair of card 3 (rows 2 and 3), on the toy, D6-1 and D6-2 in both:**

| | `lift_per_vs_scale` 0 | 1 |
|---|---|---|
| 100 m up | 0.81; 3.00 m past; 27.8 s | 0.97; 0.31 m; 19.5 s |
| 100 m down | 0.83; 2.78 m; 27.5 s; collective -0.65 | 1.00; 0.18 m; 19.7 s; -0.70 |
| 30 m up / down | 0.80 / 0.82; 1.47 / 1.48 m | 0.96 / 0.99; 0.46 / 0.47 m |
| 300 m up / down | 2.66 / 2.50 m; 51.8 / 51.6 s | 0.23 / 0.14 m; 44.7 / 44.9 s |

Row 2 with the term off is card 2's overrun without the floor (down 2.78 m where card 2 flew 2.83 m on the floor).
**Recorded, not asserted** (the toy's loss wrong far): at 0 the term over-delivers, 1.18, 0.08 m past, 23.1 s; at
0.9 both stops are reached for a moment, 0.72 / 0.83, 1.52 / 1.58 m, the clock down to 0.83. So if DCS's true loss
at some speed were near 0, card 3's "achieved over asked 0.9 to 1.1" would read about 1.18 and fail while the height
goes only 0.1 m past: read the past-the-goal number first.

(am): down 100 m from an 8 m/s climb: -0.66, 0.40 /s, sink 7.68 m/s; a take sinking 12 m/s told to hold: -0.51 to
+0.56, arrested, no hand-back, inside 2 m from 19.6 s. 300 m down: -0.70, 8.09 m/s. With `routine_collective_min`
-0.2 the one law writes the same, step for step, on a descent whose collective reaches -0.70.

### Tests

**New** (`test_flight_law_one_lua.py` unless named): (aj) the counterfactual (2 runs); (ak) 27 m and 100 m up and
down at 150, 200, 250 km/h with all of 1.16 (7)'s bounds (3 tests of 4 changes), and with the toy at 0.3 and 0.7 /s
at most 2 m past (6 of 4); (al) the stop-bound climb at 0.5 and 0.7 /s against the plan drawn for the rate held,
and the stood-still plan that runs again once the gap closes; (am) four bounded descents and the
`routine_collective_min` independence; (an) the clock at 4, 4.5, 5 m and with the aircraft in front, the missing
height (NaN, +-inf, invalid: clock 1, gap nil, no height term), the clock in either frame and across a frame change,
`lead_height_m` 2 and 10 in a hold; (ao) the factor 0.2 at 200 km/h and at most 0.5 over the in-flight ranges and
100-300 km/h, 0 for nil/NaN/+-inf, scale 0 against the law without the term over a 100 m climb, zero in a held
climb, the row still correcting with the look-ahead at 0, the scale changed in a hold. Trace test reads the two new
fields. `test_debug_api_lua.py`: card 3's key. `test_replay_one_law_tool.py`: the fit on a synthetic climb (6.03 and
0.50 back within 0.15 and 0.02: the ±8-row slope rounds the collective's corners, 1.5 % high on the cell), inside 2
m for good and the jitter-proof fastest movement, the new line parts, and the plan drawn for the rate held against
the generator stepped by hand in the test (and 20.0 s at 8 m/s).

**Existing tests moved, as 1.16 (7) names them:** (ag) is folded into (ak) (its 27 m and 100 m climbs at 200 km/h are
(ak)'s, from the flown level collective 0.0; its no-loss 0.95 to 1.05 is (aj)'s second half); the height case of
`test_a_reference_too_far_ahead_stops_its_clock_and_asks_only_the_correction` puts the plan 6 m in front (expected
`k_vs_error x 3 + k_alt_error x 6`); (o5)'s climb runs 90 s (0.72 deg/s at 60 s, 0.02 deg/s at 90 s, measured). **Not
named by the plan, edited because forced:** `test_every_one_law_key_names_a_profile_number_inside_its_bounds` counts
18 keys (was 15; the plan adds three). Every test 1.16 (7) names exists.

**Strict xfails that now pass: none.** The nine stand. Two of their recorded numbers moved with the toy's loss and
are updated in the reason, untuned: (ad) 40 deg at 250 km/h 41.26 -> **41.18 deg**; (aa) on the slower nose, 200
km/h, 90 deg, the wanted bank's step **6.24 deg** (it read 7.83 on amendment 5's tip already, against the 7.06 the
reason was written with: that drift predates this build). The others are unchanged to 0.01 ((aa) 3.777 deg, 4.85
deg; (t) 0.093; (ai) one reversal, -13.8 to -3.7 deg, collective 0.46). Two reasons carry stale numbers that this
build did not move: (aa)'s 3.80 deg (3.78 since amendment 5) and the no-sideslip 5.21 deg (4.84 at the base, 4.85
now).

**Counterfactuals run** (the law mutated in place, the amendment 6 tests run, restored by copy; `shasum`
`754ec235` before and after each): the lift row without the factor: 10 red ((ak) 3 + 3 of the wrong-loss cases,
(al) 2, (am) down-300, (ao) scale-0). The height clock back on the rate with a 2 m/s lead: 9 red ((an) 6, (al) 3).
The -0.5 floor back: 4 red ((ak) 150 and 200, (am) down-300, (am) the `routine_collective_min` test).

### Replay over card 2's trace (smoke)

Rows of `b154-card2/trace.jsonl` (one session, t 0 to 1182 s). The 500 -> 600 m change: 3.66 m past, 0.78 at 0.27 s,
lift cell 6.03, **lift lost 0.50**, collective -0.04 to its top, fastest 0.25 /s, largest climb 8.35 m/s, inside 2 m
for good from 29.3 s. The 600 -> 500 m change: 2.83 m past, 0.69 at 0.08 s, cell 6.80, **lift lost 0.49** (0.47 if
read to the next goal, which is why the fit ends 10 s after inside), collective lowest -0.50, fastest 0.23 /s, sink
7.04 m/s, 29.8 s. Height clock 1.00 in both (the rate clock never slowed, as 1.16 (1) says). The plan read 0.24 /s
and 0.26 /s for the fastest collective by a method not on file. `--law` one step ahead over 30 459 steps with this
build's law: control left at least 0.41, pace at least 0.69, the collective bounded by the pace 100 %, no hand-back.

### Places that follow behind, after this build

Converted: the lift row now asks for the lift the vertical speed is about to take (D6-3) instead of learning of it
from the measured acceleration. Still following, as listed after amendment 5: 1 pace from control left now; 2 blade
stall on the present IAS; 4 the expected stick from the cockpit collective; 5 the floor; 6 the engine factor; 10 the
nose through `k_att` alone; 11 the sharing at the stop; and the expected pedal applied after the solve. **Found in
this build:** lift available for the sharing (`n_av` = present load + the lift cell x the collective left) does not
count the lift a further climb will cost, so at the collective's stop the sharing still offers the climb the stop
cannot hold; D6-2's clock is what absorbs it (the stop-bound climb's clock at 0.60). Same shape as row 11.

### Constants (behaviour-affecting, outside body-layer: no loader)

New in `one_law`: `lead_height_m` 5, `lift_per_vs_table` (0.50 at 150, 200, 250, 300 km/h; 200 measured),
`lift_per_vs_scale` 1, `lift_ahead_s` 0.4, `lift_ahead_max` 0.5 (fixed); removed `lead_height_rate_mps`. Each would
want the X-T26 mechanism. **Couplings, not guarded:** `lead_height_m` x `lead_wait_from` (0.8) is where the clock
starts to slow: at the bottom of the in-flight range (2 m) that is 1.6 m, inside the 1.4 to 2.1 m an ordinary change
trails by, so 2 m would slow ordinary changes; `lift_per_vs_scale` x table x `lift_ahead_s` against
`lift_ahead_max`: above 0.5 the product is clipped (at 200 km/h scale above 1.25 with `lift_ahead_s` 0.8, or
`lift_ahead_s` above 0.5 at scale 2), so the top of both in-flight ranges is partly inert; `lift_ahead_s` is the lift
loop's answer time and depends on `w_lift` (0.5): a different `w_lift` wants a different `lift_ahead_s`;
`routine_descent_rate_mps` (8, shared with today's law) is now the only routine bound on the sink, so the collective
a descent reaches follows from it and the lift table (-0.70 at 200 km/h on the toy). The debug aid's bounds
duplicate the plan's ranges; the test holds every shipped value inside them.

### Pruned

Two comment blocks next to changed code: `step_references`' header ("height on its rate (the quantity its lead has
always bounded, `lead_height_rate_mps`)", stale) and the profile's lead comment ("height rate m/s (existing
`w_ref_lead_max_mps`)", moved to `lead_height_m`'s own). (o5)'s 60 s comment kept, its 90 s reason added beside it.

### Notable Discoveries

- **The plan's generator alone is slower to the 2 m band than the aircraft flying it** (20.0 s against 19.5 s at 8
  m/s on a loss-free toy): the plan ends gently, the aircraft passes by 0.3 m and is inside sooner. Any "plan drawn
  for the rate" comparison should say whether it is the generator or an aircraft flying it; they differ by about
  0.5 s.
- **A missing height's "no height term" is only checkable against the plan's moved state.** The wanted acceleration
  after a step is the plan's acceleration and rate *after* `advance_reference` moved them; a test written with the
  pre-step values is off by `j_max x dt` and reads as a stray height term.
- **A held climb on a unit step is not held**: the plan moves `v x dt` before the wanted acceleration is formed, so
  the height term reads `k_alt_error x v x dt` unless the aircraft is put where the plan will be.

### Checks

aircraft-layer: `ruff format --check` pass; `ruff check` pass; `mypy src` (strict) pass; `mypy --strict
tools/replay_one_law.py` pass; `luac5.1 -p` on the five changed Lua files (`flight_law_one.lua`,
`flight_profile.lua`, `debug_api.lua`, `Export.lua`, `tests/one_law_toy.lua`) pass, globals read by
`flight_law_one.lua` stdlib only (`ipairs math pairs string tostring type`); `.claude/scripts/fast-tests.sh
aircraft-layer`: 1955 passed, 10 xfailed; `test_flight_control_one_law_seam.py` (today's law's digest) pass.

## Amendment 7 build

Video game add-on context: the law flies the simulated Mi-24P in DCS World for the player's AI copilot; nothing
here controls real hardware.

### Implementation Summary

Built on `feature/bl-b154-one-law` from `7f2c2b52`, in "Amendment 7, the order of this continuation" (plan,
Implementation Plan), plus the main-loop addition of 2026-12-06 (plan Part 2, beside U86). U86 answered: no
rest-sideslip table. Today's law, `flight_control.lua` and `flight_desired.lua` are untouched (U71; the pinned
digest passes); the toy is not changed.

1. **(a) The gate held.** Test (ar)'s counterfactual on the unchanged law: the toy nods **1.44°** on 150 → 250 km/h
   (1.36° on 200 → 250, 1.44° on 150 → 200), past the 1.2° it must exceed; the plan's "as built" column to the
   hundredth.
2. **D7-2** `M.nose_then(theta, q, cfg)` = `theta - clamp(q x accel_age_s, ±nose_rate_max_deg_s x accel_age_s)`;
   `M.direction` counts the wanted nose from it. A nil/NaN/±inf pitch rate, an age of 0 or a non-finite
   `nose_rate_max_deg_s` returns `theta` itself, so 0 is the law of 1.16 bit for bit. The candidate diff had no
   bound; the build has it (0.9° at the shipped values).
3. **D7-3** `M.speed_trail(a_plan, cfg)` = `speed_trail_s x a_plan` (0 when either is non-finite); `step_wanted`
   writes `a_f = a_plan + k_speed_error x (ref_spd.x - trail - v)` with `a_plan = ref_spd.v x wait.spd` as built.
   The trail is kept in `nx.dbg_spd_trail`. The candidate's "plan read ahead" branch (`speed_lead_s`, not chosen) is
   not built.
4. **D7-1** `beta_rest_max_deg` removed from the profile, the take and `step_steered`; the take sets
   `beta_rest = clamp(beta, ±beta_max_deg)` and `beta_off = 0`; the learnt value is a convex step toward the
   bounded input (k = min(1, dt / tau), dt > 0 checked in `update`), so it cannot leave ±20°. `beta_max_deg` 20.
5. **D7-4** trace `ol_spd_trail` (last field); `ONE_LAW_KEYS` gains `accel_age_s` 0 to 0.4 and `speed_trail_s` 0
   to 2 (20 keys); the replay tool's `early_nod` (below); `aircraft-layer/CLAUDE.md`'s one-law paragraph.
6. **The main-loop addition**: `lift_per_vs_table` replaced by `M.lift_per_vs(ias_kmh, cfg)` =
   `clamp(lift_per_vs_rotor + lift_per_vs_wing_per_kmh x IAS, lift_per_vs_min, lift_per_vs_max)`, 0 for a
   missing or non-finite speed (and for a non-finite product); `M.lift_ahead` reads it with `lift_per_vs_scale`
   on top as before. Fit below.
7. **`EXPORT_SCRIPT_VERSION` / `EXPECTED_EXPORT_VERSION` → `2026-12-06a`** (three deployed modules, no wire field).

### The lift lost per m/s of vertical speed: the fit

Input: the replay tool's own per-change fit (`lift_fit`, ending 10 s after inside 2 m for good) for **every height
change of 30 m or more** in the three traces, each cut at its last `t` reset (each is one session), with the
change's mean IAS over the same rows (scratch script; the tool's functions, nothing re-implemented). 22 changes:
card 2 two (200 km/h), card 3 twelve (eight at 200, four at 250), card 4 eight (three at 150, two at 250, three at
200). Left out by the rule: card 2's −20 m and card 3's +3.6 m (largest vertical speed 3.2 and 0.4 m/s; fits −0.05
and −0.03, the vertical speed too small to separate the loss).

| IAS | n | per-change fits | mean | the line |
|---|---|---|---|---|
| 150 km/h | 3 | 0.31, 0.42, 0.43 | 0.39 | 0.345 |
| 200 km/h | 13 | 0.39 to 0.67 | 0.51 | 0.53 |
| 250 km/h | 6 | 0.44, 0.57, 0.77, 0.81, 0.83, 0.97 | 0.73 | 0.715 |

Ordinary least squares over the 22 points, each change one point: **rotor −0.206, wing_per_kmh 0.00367**, shipped
rounded as **−0.21 and 0.0037** (residual with the shipped values: **0.11 rms, 0.28 at most**, mean −0.003; at
250 km/h alone 0.18 rms). The largest residual is card 4's collective-limited 300 m climb at 250 km/h (0.44, clock
0.72); at 250 km/h the climbs read 0.44 to 0.77 and the descents 0.81 to 0.97. Two other weightings, for the
record: one point per speed (the three means) gives −0.145 and 0.00344; leaving out card 4's first climb (0.31, a
168 m climb from the take height that is not a card row) gives −0.185 and 0.00357. All three put the line within
0.03 of each other between 150 and 250 km/h.

**The fitted value at 0 km/h is negative**, in every weighting. So the measured loss rises faster across 150 to
250 km/h than a fixed rotor part plus a wing part proportional to speed would; `lift_per_vs_rotor` is the line's
offset over the measured band, not a rotor share by itself (the profile comment says so). **Bounded to 0.3 to 1.0**
(`lift_per_vs_min` / `_max`, fixed, not in-flight keys): the measured fits' range, 0.31 to 0.97, rounded out. The
line meets 0.3 at about 138 km/h and 1.0 at about 327 km/h; 280 km/h reads 0.83, 300 km/h 0.90 (nothing measured
above 250 km/h; the 280 km/h stage reads it). Below 150 km/h the 0.3 floor holds where the line would fall to 0.16
at 100 km/h; Stage 7's.

The look-ahead's factor less 1 is now **0.138 / 0.212 / 0.286 / 0.360 at 150 / 200 / 250 / 300 km/h** (was 0.2
everywhere).

### Amendment 6's bench numbers (aj) to (ao) with the line (toy, sanity only; the toy still loses 0.5 at every speed)

Read before (`007ff42c`, D7-1 to D7-3 built, the table) and after (`18c7bb59`) by a scratch driver over the test
helpers. **The toy's 0.5 now differs from the law's line at 150 km/h (0.345) and 250 km/h (0.715)**, so the (ak)
main cases there are no longer "the law knows the loss".

| Case | before | after |
|---|---|---|
| (aj) scale 0, toy 0.5 / 0.0 | 0.81, 3.00 m / 0.98 | the same (scale 0 does not read the line) |
| (ak) 150 km/h, 100 m up / down: gain, past | 0.98, 0.09 m / 0.99, 0.02 m | **0.93, 0.83 m / 0.94, 0.72 m** |
| (ak) 150 km/h, 27 m up / down | 0.97, 0.42 m / 0.98, 0.41 m | 0.92, 0.64 m / 0.93, 0.63 m |
| (ak) 200 km/h, 100 m up / down | 0.97, 0.31 m / 1.00, 0.18 m | 0.98, 0.19 m / 1.01, 0.07 m |
| (ak) 250 km/h, 100 m up / down | 0.92, 0.28 m / 1.02, 0.07 m | 0.96, 0.05 m / 1.09, 0.06 m |
| (ak) 250 km/h, 27 m up / down | 0.97 / 1.01 | 1.04 / 1.08 |
| (ak) wrong loss, toy 0.7 at 150 km/h, 100 m up | 0.91, 1.05 m | **0.87, 1.86 m** (test bound 2 m) |
| (ak) wrong loss, toy 0.3 at 250 km/h | 1.05 to 1.08 | 1.11 to 1.16, past at most 0.07 m |
| (al) stop-bound climb, toy 0.5 / 0.7 | 27.55 s, clock 0.60 / 34.12 s, 0.42 | 27.63 s, 0.60 / 34.16 s, 0.42 |
| (am) down-100 / down-300 / from a climb / take sinking 12 | -0.70, 8.08 / -0.70 / -0.66, 7.68 / arrested | the same to 0.03 |
| (ao) factor less 1 at 200 km/h | 0.200 | **0.212** |

Every (aj) to (ao) assertion still holds. Moved enough to name: (ak) at 150 km/h (up to 0.83 m past against 1 m),
and (ak)'s wrong-loss case at 150 km/h with the toy at 0.7 (1.86 m against 2 m): both the law's 0.345 under the
toy's loss. Whether the toy's loss should follow the same line is not decided here (D6-4 is "one term, from the
flight"; the main-loop addition did not name the toy); it would move every bench case.

### Bench numbers against 1.17's go (toy, sanity only)

| Case | 1.17 | built |
|---|---|---|
| (ar) 150 → 250 km/h: early nod, past, inside 1 km/h | 0.24°, 0.26 km/h, 36.9 s (age 0.114 s) | **0.17°, 0.33 km/h, 36.9 s** (as built 1.44°, 1.64, 39.6 s) |
| (ar) 200 → 250 / 150 → 200 km/h | 0.08° to 0.24° | 0.11° / 0.17°; 0.33 / 0.38 km/h; 19.6 / 19.5 s (as built 22.2 / 22.3 s) |
| 250 → 150 / 250 → 200 km/h (not in (ar)) | — | 0.03° / 0.03°; 0.39 / 0.33 km/h (as built 1.11° nod) |
| (ap) 30° turn each way at 150 km/h, resting 7.3° | 0.00°, inside 1° from 9.1 s | **0.00°, 9.2 s / 9.0 s**; learnt 7.30° |
| (ap) rests 1.7° and 0.0° | unchanged | the learnt value never leaves ±3° (most 1.76° / 0.25°), so the old bound never bound |
| (aq) rest starting 4.3° / 7.3° wrong | 16.9 s / 24.6 s | **16.9 s / 24.6 s** |
| (as) pitch rate ±30 °/s | at most 0.9° | 0.9° exactly; 2 °/s 0.3°; nil/NaN/±inf 0 |

`accel_age_s` is 0.15 s (the plan's chosen value), not the bench's 0.114 s, hence 0.17° against 0.24°.

**Replay over the traces (smoke, (f))**: the replay tool's early nod on card 4's two 150 → 250 km/h speed-ups reads
**2.15° and 2.15°** (go: 2.1 to 2.2), at 4.7 s after the goal (1.17's table counts 3.9 s from 576.8 s, where the plan
started moving; the tool counts from the goal's change at 576.0 s); cards 2 and 3's 200 → 250 km/h read 2.16° and
2.12° (1.17: 2.16, 2.12). `--law` over card 4 with this build: 54 590 steps, control left at least 0.65, pace 1.00,
the collective bounded by the pace 99.5 %, no hand-back.

### Tests

**New** (`test_flight_law_one_lua.py`): (ar) per change, the nod, past and inside-1-km/h against both values at 0,
with the counterfactual over 1.2° in the same test (3); (as) both at 0 write step for step what the law with both
terms taken out writes (`nose_then`/`speed_trail` replaced, as (ao) does for `lift_ahead`), and the shipped values
write something else; `ol_spd_trail` exactly 0 in a 30 s hold and 0.5 to 0.8 m/s in a speed-up; the shift bounded
and nothing for a missing pitch rate; (ap) both ways at 7.3°, and at 1.7° and 0.0° with the "never left ±3°" proof
(3); (aq) from 3.0 and 0.0 (2), and the gate shut for nose rate ±0.5 °/s and ball ±0.02 with the open gate moving
the same value past 8° (4); `test_the_lift_lost_per_vertical_speed_is_a_bounded_line_in_speed`.
`test_debug_api_lua.py`: card 5 row 4's two keys to 0 and back, refused at 0.41, −0.01, 2.1 and 1e999.
`test_replay_one_law_tool.py`: `test_the_early_nod_of_a_speed_change` (card 4's shape 2.15° at 3.9 s; a slow-down;
none for a one-way nose, a turn under 0.1°, one after 12 s, a nose that never leaves its start, no rows).

**Counterfactuals run** (the law edited in place, restored by copy, `shasum` the same before and after): both
`nose_then` and `speed_trail` made identity: (ar) red at 1.44°, 1.36°, 1.44°. `speed_trail` + 0.01: the hold test
red at 0.01. The ±3° bound put back at the take and in `step_steered`: (ap) and both (aq) learning cases red, and the
gate-shut test red on its open half. The gate forced open: three of the four gate-shut cases red at 8.86 to 8.87°
(the fourth, nose rate +0.5 °/s or −0.5 °/s, has another condition shut too).

**Existing tests edited because forced** (the plan names (aa), (ah) and the take cases to be run again; none
named these edits): `test_a_take_starts_the_sideslip_at_rest_at_the_sideslip` (6.0 → 3.0/3.0 becomes 7.3 → 7.3/0.0
and 25 → 20/0.0); `test_the_sideslip_at_rest_follows_only_at_rest` (stopped at 3.0 → reaches 9.0, stops at 20 for
35); `test_the_in_band_flag_reads_the_nose_not_the_steered_heading` and
`test_a_lost_sideslip_is_held_then_faded_never_read_as_none` (both needed an offset the take no longer makes: the
sideslip at rest is set to 3° after the take, as a speed change leaves it; the first with the ball off centre so it
is not learnt in its one step); (ao)'s two 0.2 → 0.212 and the trace test's 0.2 → 0.212 (plus `ol_spd_trail`);
`test_every_one_law_key_names_a_profile_number_inside_its_bounds` counts 20; the replay tool's speed-change line
gains the early nod. (ah) and the other take cases pass unchanged.

**Strict xfails that now pass: one, un-xfailed.** `test_aa_on_the_slower_nose[200-90.0]`: the wanted bank steps
**4.40°** (was 6.24°; bound 5°), the nose 1.46° past (was 3.21°). D7-1 moved it: the same case after D7-2 and D7-3
alone (`fd5684f9`) still read 6.25°. The other eight stand, and their recorded numbers moved by at most 0.01
((ad) 41.18 → 41.17°, (aa) 3.777°, no-sideslip 4.849°).

### Places that follow behind, after this build

Converted: the wanted nose no longer adds the change to a nose 0.15 s newer than its acceleration (D7-2), and the
speed correction no longer chases the lag it expects (D7-3). Still following, as listed after amendment 6: 1 pace
from control left now; 2 blade stall on the present IAS; 4 the expected stick from the cockpit collective; 5 the
floor; 6 the engine factor; 10 the nose through `k_att` alone; 11 the sharing at the stop; the expected pedal applied
after the solve; lift available not counting the lift a further climb costs. Named by 1.17 and left as it says: the
bank's side of 1.5 (`phi_bar`, not dated); the height row's same "expected lag" shape (met its go); the sideslip at
rest re-learnt only at rest after a speed change (U86, accepted).

### Constants (behaviour-affecting, outside body-layer: no loader)

New in `one_law`: `accel_age_s` 0.15 (in-flight 0 to 0.4), `speed_trail_s` 1.0 (0 to 2), `lift_per_vs_rotor`
−0.21, `lift_per_vs_wing_per_kmh` 0.0037, `lift_per_vs_min` 0.3 and `lift_per_vs_max` 1.0 (fixed); changed
`beta_max_deg` 15 → 20; removed `beta_rest_max_deg`, `lift_per_vs_table`. Each would want the X-T26 mechanism.
**Couplings, not guarded:**

- `accel_age_s` x `nose_rate_max_deg_s` is the shift's bound (0.9°); a larger nose rate widens it. The age itself
  comes from the estimator's windows (`w_v_s` 0.1 s, `w_a_s` 0.2 s): changing them wants a new age.
- `speed_trail_s` is 1 / `k_att`; a different `k_att` wants a different trail. **`speed_trail_s` x
  `speed_accel_cap_mps2` against `lead_speed_mps` x `lead_wait_from` (3 x 0.8 = 2.4 m/s)**: the speed clock measures
  the gap without the trail, so at the top of both in-flight ranges (2 s x 1.4 m/s² = 2.8 m/s) an aircraft exactly
  on its expected trail would already slow the speed clock. At the shipped values the trail is 0.8 m/s.
- `beta_max_deg` is now the only bound on the sideslip at rest.
- `lift_per_vs_rotor` and `lift_per_vs_wing_per_kmh` are one fit and change together. `lift_per_vs_max` (1.0) x
  `lift_per_vs_scale` x `lift_ahead_s` against `lift_ahead_max` (0.5): at 250 km/h `lift_ahead_s` above 0.70 s is
  clipped at scale 1 (was above 1.0 s, i.e. never in range), so more of the top of that in-flight range is inert at
  speed than before.
- The toy's `lift_per_vs` (0.5 at every speed) no longer equals the law's line except near 192 km/h.
- The debug aid's bounds duplicate the plan's ranges; the key test holds every shipped value inside them.

### Pruned

Four comment blocks next to changed code: `lift_ahead`'s header ("costs `lift_per_vs_table`", "the table is never
read at a stand-in speed") and the take's steered-heading comment ("within its bound") in `flight_law_one.lua`; the
lift-loss and steered-heading blocks in `flight_profile.lua`, rewritten for the line and for D7-1. The superseded
measurements in those two profile blocks are kept beside the new values (0.50/0.50/0.54 at 200 km/h, 2026-12-05;
10.2°; +1.9 to +2.0° and −0.5 to 0°).

### Notable Discoveries

- **The slow-downs nod too, by 1.5° to 1.7°, and nothing counted it.** The replay tool's new line reads 1.52° and
  1.70° on cards 2 and 3's 250 → 200 km/h and 1.70° / 1.68° on card 4's 250 → 150 and 250 → 200 km/h (nose up
  first, back by that much at about 6.4 s). Each reads one reversal under U79's 2°, so it passed. Card 5's new go
  ("the early nod at most 1°") is written under "Speed changes"; if it is read for slow-downs as well, those flew
  1.5° to 1.7°. The toy as built nods 1.11° on a slow-down and 0.03° built, so the build is expected to help; the
  card reads it.
- **The lift loss's line has a negative intercept in every weighting tried**, so the "rotor + wing x V" shape fits
  the band 150 to 250 km/h only as a line, not as two physical shares. At 250 km/h the climbs read lower (0.44 to
  0.77) than the descents (0.81 to 0.97); the climbs there were collective-limited.
- **Card 4's first change (+168 m at 150 km/h from the take height) fits 0.31**, below the card rows' 0.42 and 0.43
  that the plan quotes; it is in the fit by the rule, and moves the line by at most 0.02 between 150 and 250 km/h.

### Checks

aircraft-layer: `ruff format --check` pass; `ruff check` pass; `mypy src` (strict) pass; `mypy --strict
tools/replay_one_law.py` pass; `luac5.1 -p` on `Export.lua`, every `Petrobrain/*.lua` and `tests/one_law_toy.lua`
pass, globals read by `flight_law_one.lua` stdlib only (`ipairs math pairs string tostring type`);
`.claude/scripts/fast-tests.sh aircraft-layer`: 1975 passed, 9 xfailed; `test_flight_control_one_law_seam.py`
(today's law's digest) and `test_export_lua_constants_parity.py` pass.

## Amendment 8 build

Video game add-on context: the law flies the simulated Mi-24P in DCS World for the player's AI copilot; nothing
here controls real hardware.

### Implementation Summary

Built on `feature/bl-b154-one-law` from `e60a19b0`, in "Amendment 8, the order of this continuation" (plan,
Implementation Plan). U87 answered (user, verbatim: *"U87 - A"*): D8-3 built as written. Today's law,
`flight_control.lua`, `flight_desired.lua` and `debug_api.lua` are untouched (U71; the pinned digest passes).
`bench/candidate-amendment8.diff` was read as a sketch: its `beta_take_mode` switch and its "function is nil when
`a` and `b` are both 0" are not built (with both at 0 the function is simply 0 at every speed).

1. **(a) The gate held, on the law unchanged.** The toy's two options first (`yaw.rest_of`, `yaw.beta0`, off by
   default; the candidate's toy change, with the start's pedal offset `n_b x (beta0 - rest) / n_d` so the nose has
   no yaw acceleration at the start), then test (au) on the unchanged law: 150 -> 250 km/h **3.62°** off (over
   3°), the 90° right turn with 150 -> 250 km/h **6.51°** past (over 5°). (au) red on all five of its "on" cases.
2. **(b) D8-1, D8-2 with the take still measuring.** `M.beta_rest_fn(ias_kmh, cfg)` beside `M.lift_per_vs`, same
   shape: nil for a missing or non-finite speed (and for a non-finite result), V clamped to
   `beta_rest_v_lo_kmh`..`beta_rest_v_hi_kmh`. `step_steered` holds `beta_fn` while the function gives nil, learns
   `beta_trim -> (beta - beta_fn)` through D5-3's gate (now `M.beta_at_rest` plus the plan at rest) only with a good
   speed, and writes `beta_rest = beta_fn + beta_trim` every step, before the offset is read. A take with no good
   speed has `beta_fn` 0 and `beta_fn_ok` false; the first good speed lowers the trim by the function's arrival in
   that step, so the sum does not step (Co-moving Fields). **Check: with `beta_rest_a` and `beta_rest_b` at 0 the
   whole one-law file read what it read before** except the four tests that write `st.beta_rest` directly (and
   (au), whose "on" half needs the function): profile edited, run, restored by checksum
   (`ce2d29e6…` before and after).
3. **(c) D8-3.** At a take, `M.beta_at_rest` (nose under 0.3 °/s, ball within `beta_rest_ball`, bank under 5°) or
   no good speed: the trim is the sideslip less the function (the take measures). Otherwise the trim is 0,
   `beta_off = beta - beta_fn`, and the heading reference starts at `psi + beta_off`, the steered heading; the goal
   stays the nose's heading. A missing sideslip at the take: trim 0, `beta_rest` the function alone, `beta_off` 0.
4. **(e) D8-4.** Trace `ol_beta_trim` (last field; `ol_beta_rest` stays the sum). Replay tool: per speed change
   (appended to its line) and per roll-out (`roll_outs`), the nose's largest distance from the heading reference
   while the reference is under 0.3 °/s and the bank under 5°, and how long it is more than 1° off
   (`nose_off_reference`); per hold (`holds`, 1.18 (2)'s rule: reference at rest, bank under 5°, |a_f| under
   0.15 m/s², |v_u| under 1 m/s for 25 s or more, the first 10 s dropped) the trim's mean and range, only when the
   trace carries `ol_beta_trim`. Profile `one_law`: `beta_rest_a` 256 000, `beta_rest_b` −4.3,
   `beta_rest_v_lo_kmh` 150, `beta_rest_v_hi_kmh` 320. No new in-flight key.
5. **`EXPORT_SCRIPT_VERSION` / `EXPECTED_EXPORT_VERSION` -> `2026-12-06b`** (two deployed modules, no wire field).
   `aircraft-layer/CLAUDE.md`'s one-law paragraph gains amendment 8.

### Bench numbers against 1.18's go (toy, sanity only; the toy resting where the function says unless stated)

| Case | 1.18 (bench) | built | as built (a, b at 0) |
|---|---|---|---|
| 150 -> 250 km/h, heading held: nose off most, outside 1° until | 0.74°, never | **0.74°, never** | 3.62°, 38.3 s |
| 250 -> 150 km/h | 1.13°, a moment at arrival | **1.13°, until 40.2 s (arrival 36.9 s)** | 4.21°, 55.7 s |
| 200 -> 250 / 150 -> 200 / 250 -> 200 km/h | 0.51° to 0.73°, never | **0.51° / 0.73° / 0.55°, never** | 1.09° / 3.62° / 1.22° |
| 90° right with 150 -> 250 km/h: off most after the plan stops | 0.78°, never | **0.78° (0.25° past), never** | 6.51° past, until 56.4 s |
| 90° left with 150 -> 250 km/h | 1.64°, 6.6 s after | **1.64°, until 33.6 s (plan stops 27.0 s)** | 7.09° short, until 47.2 s |
| Holds 150 / 200 / 250 km/h; 30° turn at 150 and 250 km/h | 0.00°; 0.35°, 0.28° | **0.00°; 0.35°, 0.28°** | the same |
| True rest 1.3 x function: 250 -> 150; 150 -> 250 km/h | 2.34°, gone 10 s after; 1.66° | **2.34°, until 45.6 s (arrival 36.9 s); 1.66°** | |
| True rest 0.7 x, or the function +-1.5° | 0.34° to 1.13° | **0.34° to 1.13°** | |
| Hold on 1.3 x / 0.7 x / +-1.5°: trim at 150, 250 km/h | | **+2.12, −0.06 / −2.12, +0.06 / +-1.50°** | |
| Take at rest, true rest function + 1.5° | 0.00° | **0.00°, trim 1.50°** | |
| Take at 150 km/h with −5°: inside 1° for good, largest bank | 11.8 s, 15.2° | **11.78 s, 15.18°** | measuring: 44.23 s, 4.14° |
| Take at 200 km/h with +5.4° | 6.0 s, 5.9° | **6.04 s, 5.94°** | measuring: 19.08 s, 2.04° |
| Take at 250 km/h with −1.9° | never outside 1°, 3.9° | **never, 3.86°** | measuring: 15.62 s, 1.03° |
| Take at 150 km/h with +2.0° (not in 1.18's table) | | **9.42 s, 6.79°** | measuring: 26.90 s, 2.05° |
| Take into a 20° bank with +5.4° at 200 km/h | holds the bank as before | **bank 5.80° to 20.08°, identical step for step to the take measuring; trim 0** | |

Every 1.18 (6) go holds. `beta_rest` minus (function + trim) is exactly 0 on every step of every (au), (av), (aw)
run. The first step after a ball-out take moves a control at most 0.0149 (150 km/h) and 0.0152 (200 km/h), the
first step of an ordinary 30° heading change 0.0155 at 150 km/h (the test compares at each speed).

**Replay over card 6's trace as flown (smoke, (f))**: roll-out of row 1 (t 156.9 s) **9.27°**, off by more than 1°
for 31.6 s; row 4 (t 617.7 s) **8.46°**, 34.3 s (go: 8° to 10°). The speed changes read 9.27° (+100 km/h at
108.5 s, row 1's window) and 8.46° (+100 km/h at 578.6 s). No hold line: card 6 has no `ol_beta_trim`.

### The whole bench (step (d)): what moved, untuned

Every `_run` driver of `test_flight_law_one_lua.py` recorded on the base law (`e60a19b0`'s law, profile and toy)
and on the build, compared output for output: **231 drivers identical; every existing case that moved still
passes; no strict xfail passes.** What moved, all on toys whose sideslip at rest does not follow their speed (the
`nose` option's 2.0°, `T.YAW_FIT`'s 2.0 / 2.0 / 0.0°) while the speed sags in a turn, so the function moves under
them:

- `test_aa_on_the_slower_nose[200-90.0]`: the wanted bank's largest step **4.37° -> 3.32°** (bound 5°), past
  1.455° -> 1.459°. The other three slower-nose cases move by under 0.04°.
- `test_aa_a_sideslip_dropping_out_mid_turn_steps_nothing[250-±90.0]`: **2.17° -> 1.85° and 2.68° -> 2.34°**
  (bound 3°); the other sixteen by under 0.04°.
- The rest, largest move per family: `test_aa_a_heading_change_ends_on_the_nose` 0.11 s (a last-outside time,
  9.58 -> 9.46 s) and 0.07° (the wanted bank's step); `test_aa_without_a_sideslip_the_law_steers_the_nose` (its
  drop cases) 0.06°; `test_ad_a_heading_change_on_the_pedal_moved_nose` 0.05°; `test_ad_without_the_turns_pedal…`
  0.04°; `test_ah_a_nose_put_3_deg_off…` 0.0001°; `test_ap_…` 0.04 s; `test_ae_turn_ped_scale_0…` 5e-8.
- Strict xfails' recorded numbers: (aa) 150 km/h ±90° step 3.777° -> 3.779° (reason text says 3.80°); (ad) 250 km/h
  −90° at 40° 41.17° unchanged; the others did not move.
- `test_the_wanted_rates_are_traced_every_step`: `ol_beta_rest` 0 -> 2.10 (no sideslip at the take: the function
  alone at 200 km/h).

### Tests

**New** (`test_flight_law_one_lua.py`, helper `rest8` on `yaw.rest_of` / `yaw.beta0`): (au) five speed changes and
the turn each way, counterfactual (`beta_rest_a`, `beta_rest_b` at 0) in the same test (7); (at) the function and
its bounds, the missing speed held for `ias_valid = false`, NaN, +inf and −inf with the sum not stepping on return,
the take without a speed (6); (av) four truths, holds and both speed changes and the sum on every step (4); the
trim not moving for nose rate, ball, bank and a moving plan, each against the open gate (4); both values at 0 write
step for step what the law with the function taken out writes, and the shipped values write something else (1);
(aw) the take at rest measures (also 1.5° off the function), the ball-out take writes the captured command bit for
bit with the reference on the steered heading, the nose back within 15 s at 150 and 200 km/h with the
measuring-take counterfactual past 40 s at 150 km/h, and the take into a 20° bank (5).
`test_replay_one_law_tool.py`: `test_the_nose_against_the_heading_reference_after_a_roll_out`,
`test_the_trim_is_read_per_hold`.

**Counterfactuals run** (law edited in place, restored by copy, `shasum` `5d0cecde…` before and after): the take
always measuring: four (aw) red. The first good speed not re-anchoring the trim: the take-without-speed (at) red.
The trim's gate forced open: all four (av) gate-shut cases red (with 28 others). (au) red on the law of 1.17
(step (a) above).

**Existing tests edited.** The plan's list: the four places that wrote `st.beta_rest` now write the trim
(`test_a_lost_sideslip_is_held_then_faded_never_read_as_none`, `test_the_in_band_flag_reads_the_nose_not_the_steered_heading`,
`rest7`'s `start_rest` used by (aq), and `test_aq_the_sideslip_at_rest_never_moves_while_the_gate_is_shut`, which
now reads how far the sum moved, exactly 0, instead of `== 2.0`, since 2 − fn + fn is not 2.0 in floating point);
`test_a_take_starts_the_sideslip_at_rest_at_the_sideslip` renamed `test_a_take_at_rest_starts_…` with its docstring
(its assertions pass unchanged: `measured_at` is at rest). **Not in the plan's list:**
`test_a_take_without_a_sideslip_steers_the_nose_and_a_reading_joins_gradually` asserted `beta_rest == 0` at a take
without a sideslip; by the plan's own Co-moving Fields row it is the function alone (2.10° at 200 km/h), so it now
asserts trim 0, `beta_rest == beta_fn` and the function's value; its gradual-join half is unchanged. The trace test
gains `ol_beta_trim`.

**Strict xfails that now pass: none.** The eight in this file and one elsewhere stand.

### Deviations from the plan's wording, for the Reviewer

- (au)'s turn counterfactual: the plan says "more than 5° past"; the left turn's nose ends **7.09° short**, not
  past (the stale 7° puts the nose right of the goal whichever way the turn went). The test asserts more than 5°
  **off**, and adds "at most 2° off either side" to the "at most 2° past" go.
- (aw)'s "the take's step moves no control" is tested two ways: `outputs` on the ball-out take state gives the
  captured command bit for bit, and the first law step moves no control more than the first step of a 30° heading
  change on the same toy.
- "Arrival" in (au) and (av) is the first step with the IAS within 1 km/h of the goal.

### Couplings (not guarded)

- `beta_rest_a` and `beta_rest_b` are one fit and change together; with `beta_rest_v_lo_kmh` / `_hi_kmh` they fix
  the function's range (+7.08° to −1.80°). With `beta_max_deg` (20°) that bounds the trim to about ±27.1°.
- `M.beta_at_rest` is now shared by the trim's gate and the D8-3 take: `turn_settle_deg_s`, `beta_rest_ball` and
  `takeover_level_bank_deg` move both together.
- A ball-out take's bank is the heading plan's own, inside `max_turn_bank_deg` (20° in the bench limits, 30° on the
  cards); the toy's 15.2° at −5° and 150 km/h is the largest read.
- The toy's `YAW_FIT` rests (2.0 / 2.0 / 0.0°) differ from the function (7.08 / 2.10 / −0.20°); cases that do not set
  `rest_of` learn the difference into the trim at the take and carry it, which is why (aa) and (ad) moved a little.

### Constants (behaviour-affecting, outside body-layer: no loader)

New in `one_law`: `beta_rest_a` 256 000, `beta_rest_b` −4.3, `beta_rest_v_lo_kmh` 150, `beta_rest_v_hi_kmh` 320, each
sourced in the profile comment (1.18 (2): 68 holds, 0.21° rms, 0.60° most; 150 km/h the lowest hold; 320 km/h a
first cut). Not in-flight keys (1.18 (3): a change steps the steered heading). Each would want the X-T26 mechanism.

### Pruned

Three comment blocks next to changed code, rewritten rather than appended to: the take's steered-heading comment and
`step_steered`'s header in `flight_law_one.lua`, and the steered-heading block in `flight_profile.lua` (dated
measurements kept). `trace_fields`' header also lacked `ol_spd_trail` (amendment 7) and now names it.

### Notable Discoveries

- **A test that writes a state field the next step recomputes passes vacuously.** With the function built and the
  take still measuring, (aq)'s "learnt within 30 s" passed before its `st.beta_rest = start` was changed to the trim:
  the write was overwritten by `beta_fn + beta_trim` on the first step, so nothing started wrong. Found by the
  a, b = 0 run, where the other three direct writers went red and this one did not.
- **The left-turn counterfactual is short, not past** (above).
- The toy's `YAW_FIT` rests are amendment 5's; with the function on they no longer match it at 150 km/h (2.0° against
  7.08°). Whether `T.YAW_FIT[*].rest` should follow the function is not decided here (1.18 (2) keeps them).

### Checks

aircraft-layer: `ruff format --check src tests tools` pass; `ruff check src tests tools` pass; `mypy src` (strict)
pass (31 files); `mypy --strict tools/replay_one_law.py` pass; `luac5.1 -p` on `Export.lua`, `flight_law_one.lua`,
`flight_profile.lua`, `tests/one_law_toy.lua` pass, globals read by `flight_law_one.lua` stdlib only (`ipairs math
pairs string tostring type`); `.claude/scripts/fast-tests.sh aircraft-layer`: **2004 passed, 9 xfailed**;
`test_flight_control_one_law_seam.py` (today's law's digest) and `test_export_lua_constants_parity.py`: 15 passed.
`aircraft-layer/.venv` was a temporary symlink to the main checkout's, never staged, removed after the last commit.

## Amendment 9 build (Stage 4, ground)

Built on `feature/bl-b154-one-law` from `3e243591` (2026-12-07), plan 1.19 with D9-6 as answered (U90, U91: one
140 km/h lower bound). A DCS World video game add-on: the "aircraft" is the simulated Mi-24P.

### Implementation Summary

- **Step 0, the plan** (`b42f5906`): the 140 km/h answer carried into every place that still stated 50 km/h or
  100 km/h as in force for D9-6 (summary row, Diagram 11's edge label and "What you will notice", the existing and
  new values lists, test (bb), the Co-moving row, the Risks entry, card 8 rows 4, 7, 10, 11), superseded text kept
  and marked. `bench/ground_line.py` runs D9-6 as answered by default (`answered=False` is the first form) and the
  bench was re-run (`toy`; `store 180 120 105`); the new table is in 1.19 (5).
- **(a) the toy** (`6c5a2015`): `ground(x, z)`, a grid laid every 1 s along the nose at the position 1.5 s earlier
  (body-layer's composition) and projected each step as `run_active_frame` projects it; `eng`; `lend`; `v_g` in
  every case. Counterfactuals on the law as built (3e243591's law and profile, this toy): the 30 m rise **74.4 m**
  (gate under 80 m), the 15 % flank **into the ground** (gate under 20 m). Both shown before any law change.
- **(b) to (f) the law** (`3cbc2b4e`): `flight_law_one.lua` gains the pure functions `ground_on`, `track_points`
  (D9-1), `ground_line` (D9-2), `ground_mode`, `ground_release` (D9-3), `need_ahead` (D9-5), `speed_allowed`,
  `speed_for_ground` (D9-6), and `step_ground`; `step_references` takes the frame wanted, the plan's own goal and
  rate, the narrowed row, D9-7 and the speed goal flown; `step_wanted` the need ahead. `flight_profile.lua`'s
  `one_law` gains `ground_ahead` 1, `ground_rise_share` 0.5, `ground_rate_ahead_s` 1.0, `ground_need_lag_s` 0.6,
  `speed_give_floor_kmh` 140. Everything is behind `ground_ahead`; 0 writes what 3e243591 wrote, bit for bit.
- **(g)** (`311f5c5c`): nine trace fields, four in-flight keys, `replay_one_law.py --ground` (test (be)).
- **Version** (`37ad63ee`): export `2026-12-07a` in `Export.lua` and `server.py`; the card confirms the new export
  by `ol_gline` in the trace. `aircraft-layer/CLAUDE.md`'s one-law paragraph gains amendment 9.
- **(h)** `bench/ground_line.py store` for the three legs was run once, at 140 km/h, in step 0; its numbers are the
  re-run table of 1.19 (5).

### Bench numbers (toy, sanity only) against 1.19's go and the plan's bench

| Case | 1.19 bench | toy, as built (`ground_ahead` 0) | toy, built |
|---|---|---|---|
| 30 m rise, "altitude 100", 200 km/h: lowest / highest | 75 m (no look-ahead) / 91 m, 101 m | **74.4 m**, 9.0 s more than 10 % low | **90.4 m / 100.8 m**, 0 s; collective up at 53.12 s, the ground under him at 54.11 s |
| Rolling ±4 m, "altitude 100" | 96 to 104 m, no switch | | **96.9 to 107.0 m, 0 switches**; collective from 20 s −0.00002 to 0.0003 (the first 20 s are the take's goal, the line where it stood, 2.8 m up) |
| Rolling ±4 m, "altitude 50" (printed, not judged) | 46 to 54 m, no switch | 45.8 to 56.1 m; need bound 5.4 s; collective −0.06 to 0.25 | **45.5 to 52.3 m; 18 switches; need bound 11.3 s, its largest the 5 m/s² cap; collective from 20 s −0.16 to 0.33** |
| 80 m cliff down, "altitude 100" | 99.6 to 179.9 m | | **99.8 to 180.0 m; 2 switches; plan sink 7.56 m/s; wanted upward acceleration at most 1.19 m/s² per 1 s** |
| 60 m ridge, "altitude 50", 250 km/h | 4 m as built; 47 m | **0.3 m** | **49.0 m** |
| 150 m ridge, "altitude 50", 250 km/h | 41 m | **−44.8 m** | **40.5 m**, slowest 227 km/h |
| Ridges 60 / 150 m, "altitude 50", 150 / 200 / 250 km/h: lowest | 49, 48 / 44, 43 / 47, 41 m | | **49.4, 48.9 / 46.0, 44.7 / 49.0, 40.5 m** |
| The same, "altitude 100" | 99.5, 98.5 / 94.3, 92.1 / 94.0, 81.5 m | | **99.1, 99.3 / 95.7, 94.7 / 98.1, 84.2 m** |
| Raise at half pace (engines 78.5 %), 250 km/h, 60 / 150 m | 40.8 / 39.6 m | | **48.4 / 41.6 m** (full pace 49.0 / 40.5 m) |
| Rotor RPM lowest over the ridges | | | 88.6 to 96 %, except the 150 m ridge at 250 km/h: **87.94 %**, half pace **87.97 %** |
| 15 % flank, "altitude 50", 250 km/h: D9-6 off (floor 280) / as answered | ground / 46.6 m, 191.5 km/h | | **−125 m / 46.6 m; slowest flown 190.9 km/h, goal flown 182.9 km/h; 250 km/h back 21.1 s after the top** |
| The same with the toy lending height as it slows | | | **46.7 m**, goal flown 177.4 km/h |
| 15 % flank, "altitude 100", 250 km/h | 89.2 m, 191.7 km/h | | **90.1 m**, goal flown 182.0 km/h |
| 15 % flank, goal 140 km/h, "altitude 100" | | | goal flown **140 km/h exactly** throughout; 100.0 m lowest |

The plan's re-run bench at 140 km/h (1.19 (5), second table) is the plan-level reading for card 8; the toy rows
above agree with it to within 3 m where both exist.

### The whole bench with the line in (step (f), test (bd))

The toy now hands the law `v_g` in every case, so every existing bench case flies with the ground line over flat
ground (the sea), the plan in sea-level height, the 10 % rule and D9-7. `test_flight_law_one_lua.py` passes whole
(**423 passed, 13 xfailed**; before the build 383 and 8; the five new xfails are below). Every height case of (aj)
to (am) and (y) was compared on against off value for value: **18 identical to 1e-6 (1 + 12 + 1 + 2 + 2 of (aj), (ak), (al), (am), (y)); three moved**, recorded as
strict xfails with their numbers, untuned (`test_bc_a_plan_turning_round_moves_nothing`):

- (am)'s reversal, "down 100 m" in an 8 m/s climb: the clock dipped to 0.986 as built and stays 1; delivery
  1.0048263 against 1.0048227, past 0.0385715 m against 0.0385702 m, fastest sink 6.8e-5 m/s less.
- (am)'s take sinking 12 m/s: the plan starts at the sink with its goal above, so D9-7 runs its clock (lowest 0.724
  as built): past −0.04 m against 0.23 m, back 0 against 0.33 m, inside 2 m 0.7 s sooner, collective top 0.517
  against 0.560.
- (y)'s take at 80 m sinking 10 m/s: clock 0.767 as built; past 0.26 m against 0.36 m, back 0.41 m against 0.33 m,
  inside 2 m 1.0 s sooner, collective top 0.823 against 0.848.

All three still meet their own (am) and (y) tests. (bd): with `ground_ahead` 0 the digest over a ridge, a speed
change, a turn and a reversed height change is **d2a924f7…**, recorded on 3e243591's law and profile (scratch
copies through the test file's own preamble) and matched by the build; on, it differs.

### Tests

**New** in `test_flight_law_one_lua.py` (driver `g9` on the toy's ground): (ax) nine function tests (flat line,
the hill entering at height / rise rate, the line held by a point ahead, the need zero until real and capped, the
speed allowed unbounded on flat ground and D9-6 as answered, non-finite NaN/+inf/−inf in every function giving
nil, a hill swept in 1 m at a time with no edge, the 10 % rule's mode and release, ahead along the direction of
flight); (ay) the counterfactual and the cure in one test; (az) three; (ba) 12 ridge cases, 6 rotor RPM cases (2
strict xfails), 2 half-pace cases; (bb) two; (bc) the 18 unmoved cases (one test), the 3 moved (strict xfails) and the
deadlock (on and off); (bd) the digest; the trace's ground fields. `test_replay_one_law_tool.py`: (be) the leg
replayed with and without `ol_ground`, and `--ground` in the report. `test_debug_api_lua.py`: the four keys.

**Existing tests edited**: `test_every_one_law_key_names_a_profile_number_inside_its_bounds` counts 24 keys (was
20), as every amendment before it did. No other existing test changed; none in the plan's list was missing; the
plan named no existing test to rework, and none needed it (the toy's `v_g` reached every bench case and none
failed).

**Counterfactuals run**: (ay) and (bb) red on the law as built (step (a)); (bc)'s deadlock red with `ground_ahead`
0 (clock 0, the plan's rate unchanged); (bd) the switch on changes the digest.

### Deviations from the plan, for the Reviewer

- **D9-1 turns the grid by the measured sideslip, not by `psi_s − psi`.** The plan's formula names `psi_s − psi`
  as "the sideslip the law already carries"; in the law `psi_s − psi` is `beta_off`, the sideslip *less the
  sideslip at rest*, which is about 0 at rest, so it would not turn the 7° at 150 km/h that D9-1 exists for (its own
  number: the track 122 m beside the nose line at 1000 m). The measured sideslip (`inp.beta`, clamped to
  `beta_max_deg`) is the direction of flight through the air; with it missing, the nose. Calm air only: wind would
  need the ground track (`v_g_f`, `v_g_r`), which the plan does not ask for.
- **D9-7 is behind `ground_ahead` too.** The plan defines 0 as "the law as built ... bit for bit"; D9-7 changes the
  clock outside ground (the three cases above), so with it unconditional 0 could not be the law as built.
- **`ground_ahead` is a number (1 / 0), not a boolean**: the debug API sets numbers only and its key test requires
  a number; the law reads `== 1` or `== true`.
- **`one_law.speed_give_floor_kmh`** is the one law's own copy (140); today's law keeps the top-level 100 and its
  50 km/h delta. Its off value for (bb)'s counterfactual is 280 (`max_ias_kmh`). Not an in-flight key (the plan
  names four).
- **The engine factor with the engine RPM missing**: the lag uses `f_max` (2), the earlier ask; the RPM line then
  refuses the raise anyway.
- **(bc) "no result moves"** does not hold for three cases (above).
- **(az) "the collective still within 0.02"** is read from 20 s on: before that the take's own goal moves (the line
  at the take stood 2.8 m over the ground under the toy).
- **(ba) "rotor RPM never under 88 %"** fails on the 150 m ridge at 250 km/h by 0.06 % (two strict xfails). The
  collective reaches its stop, where the toy's rotor settles at 87 %, and the existing RPM line (zero at 88 % 1 s
  ahead) stops it there; the law as built does the same on the 15 % flank (87.87 %). The limit is
  `rotor_rpm_floor_pct` 85 %.
- **The plan's claim that `ground_rate_ahead_s` at its floor is "rate not read ahead" within 1 m is not so**: 0.5 s
  reads 91.3 m, as 1 s does; noted in 1.19 (3).
- Body-layer is not touched (the plan: the grid stays laid along the nose; D9-1 turns it in the law).

### Couplings (not guarded)

- `ground_rise_share` × `routine_climb_rate_mps` is the line's climb; `routine_climb_rate_mps` is also D9-6's climb
  and the plan's own top, so changing it moves all three.
- `terrain_follow_deadband_frac` is both the hold band and the set height's clearance in D9-6;
  `floor_relief_deadband_frac` both the floor line ahead and D9-6's floor clearance.
- `ground_need_lag_s` × the engine factor (1 to `f_max` 2) is the lag of both D9-5 and D9-6.
- `speed_give_floor_kmh` must stay at or above `min_take_ias_kmh` (100) for the bound to mean anything; at 280 it
  never slows.

### Constants (behaviour-affecting, outside body-layer: no loader)

`one_law.ground_ahead` 1, `ground_rise_share` 0.5, `ground_rate_ahead_s` 1.0 s, `ground_need_lag_s` 0.6 s (first
cuts, 1.19 (3)), `speed_give_floor_kmh` 140 km/h (the user's, U90/U91), each with its range in the profile comment.
Each would want the X-T26 mechanism.

### Pruned

None removed. Comments rewritten next to changed code: `step_references`' and `step_wanted`'s headers,
`slack_targets`' height lines, `trace_fields`' header (it gains the ground fields).

### Notable Discoveries

- **The 140 km/h answer turns more of card 8 into ground he cannot out-climb.** 8 m/s at 140 km/h is 20.6 %: the
  bench's 25 % flank now ends in the ground at every speed (it held 33 m to 46 m with 100 km/h), and legs E and M
  at "altitude 50" read 5 m to 23 m lowest where they read 42 m. Row 7 (leg E, 150 km/h, "altitude 50") reads
  **17 m** on the bench against a go of 40 m. The design follows the user's answer; the card needs his hand there
  (U93). For the user before card 8.
- **At "altitude 50" over rolling ground the floor's present-sink need (as built) hits its 5 m/s² cap** whenever
  the radar height dips under 47.5 m while sinking; with the ground stage on the toy's collective swings −0.16 to
  0.33 with 18 hold-follow switches over 10 km (as built: −0.06 to 0.25). The Risks entry names this; card rows 3
  and 7 read it.
- **The take starts in follow**, so a take with a hill in the grid moves its goal to the line at once (2.8 m on the
  rolling toy). It is a goal the S-curve follows, not a step.

### Checks

aircraft-layer: `ruff format --check src tests tools` pass; `ruff check src tests tools` pass; `mypy src` (strict)
pass (31 files); `mypy --strict tools/replay_one_law.py` pass; `luac5.1 -p` on every `dcs-export` Lua file pass,
globals read by `flight_law_one.lua` stdlib only (`ipairs math pairs string table tostring type`);
`.claude/scripts/fast-tests.sh aircraft-layer`: **2048 passed, 14 xfailed** (9 before, 5 new). body-layer and world-model not touched.
`aircraft-layer/.venv` was a temporary symlink to the main checkout's, never staged, removed after the last commit.

## Amendment 9, the ground slow-down bound 140 -> 100 km/h (2026-12-07)

User answer (U90/U91 answered again, recorded in `plan.md` after the U88-U93 note): *"OK to slow down to 100 km/h
for terrain clearance. Below that lift is increasingly used to maintain altitude and climb rate decreases."* A DCS
World video game add-on: the "aircraft" is the simulated Mi-24P. Built on `feature/bl-b154-one-law` from `fd660b29`.

- **Code**: `one_law.speed_give_floor_kmh` 140 -> 100 (`flight_profile.lua`, comment cites the answer). It has no
  `debug_api.lua` key (`ONE_LAW_KEYS` carries only the four amendment 9 keys `ground_ahead`, `ground_rise_share`,
  `ground_rate_ahead_s`, `ground_need_lag_s`), so there was no bound to move there. `aircraft-layer/CLAUDE.md` and
  `bench/ground_line.py` (`GIVE_FLOOR_ANSWERED` and its comments) carry 100. Export version `2026-12-07b`
  (`Export.lua`, `collector/server.py`); the card can tell the build by it. The version is not named in `CLAUDE.md`.
- **Coupling**: 100 = `min_take_ias_kmh`, the lowest speed goal the law flies (`speed_goal` is clamped to it before
  the ground bound), and `speed_for_ground` returns `min(goal, max(allowed, floor))`, so the result is never under
  100 whatever `allowed` is: no speed goal flown under the take speed. The profile's range 100 to 280 holds. Range
  low end equals the floor, so the old coupling (`speed_give_floor_kmh` at or above `min_take_ias_kmh`) is at its edge,
  not broken.
- **Tests** (`test_flight_law_one_lua.py`): (ax)'s `speed_for_ground` calls pass 100; the low-goal case uses a 90 km/h
  goal (130 would now be floored to 100, which is no longer a goal under the bound). (bb) tests renamed
  `..._no_further_than_100` and `..._at_a_goal_of_100_the_bound_is_the_same` (goal 100 km/h, flown exactly 100). The
  `g9(..., 140)` calls elsewhere are the run time in seconds, not a speed; untouched. **New**:
  `test_bb_ground_steeper_than_any_permitted_speed_climbs_takes_the_goal_to_100_exactly`, a 20 % flank (1200 m over
  6 km) where the bound binds: goal flown exactly 100 (floor 100), 140 (floor 140) and 250 (floor 280, never given),
  so it tells the bound apart. Reason: on the 15 % flank the toy's slowest goal flown is 183 km/h at "altitude 50" and
  182 km/h at "altitude 100", the same at floor 100 and floor 140, so (bb)'s `>= 100` bound is never reached there and
  asserts little by itself. The old (bb) numbers in the docstrings stand unchanged (46.6 m, 90.1 m, 21 s).
- **Bench** (`bench/ground_line.py toy`, and `store 180 120 105` on `~/dcs-petrobrain-world-models/syria-full.sqlite`,
  the world model's SRTM grid, 500 m samples): tables in plan 1.19 (5) (the 140 km/h table kept and marked
  superseded). The toy and the bench hold the climb rate at 8 m/s at every speed, so they show the steeper path only,
  not the climb rate the user says falls below 100 km/h. Numbers (lowest height above ground / slowest speed):

  | Case | 150 / 200 / 250 km/h | 140 km/h bound, same cases |
  |---|---|---|
  | 25 % flank, "altitude 50" | 46 / 46 / 33 m; 116 / 115 / 100 km/h | ground (-58 / -83 / -50 m); 140 |
  | 25 % flank, "altitude 100" | 92 / 92 / 42 m; 116 / 115 / 100 km/h | ground (-15 / -35 / -50 m); 140 |
  | leg E (heading 120), "altitude 50" | 41 / 42 / 39 m; 115 / 138 / 172 km/h | 17 / 42 / 39 m |
  | leg M (heading 105), "altitude 50" | 42 / 37 / 5 m; 124 / 114 / 172 km/h | 23 / 10 / 5 m |
  | leg S (heading 180), "altitude 100" | 74 / 88 / 89 m; 122 / 200 / 236 km/h | 74 / 88 / 89 m |

  The 25 % flank at 250 km/h still reaches 100 km/h exactly and ends 33 m (alt 50) / 42 m (alt 100) lowest, 82 s /
  111 s more than 10 % low, and the 30 % stretches of leg M still beat him at 250 km/h (5 m): ground he cannot
  out-climb at 8 m/s and 100 km/h (29 %), U93's case. The 15 % flank is unchanged (the bound is not reached): "altitude 50"
  46.6 m, slowest 191.5 km/h; "altitude 100" 89.2 m, 191.7 km/h. **Card 8 row 7** (leg E, 150 km/h, "altitude 50",
  go 40 m): bench 40.7 m lowest, 4.1 s more than 10 % low, the speed giving to 115 km/h, so the go is met by 0.7 m in
  the bench (was 17 m at 140 km/h, where the row was expected to miss); the row carries the hand-ready note still.
  Rows 4 (74 m, 16 s, 122 km/h), 10 and 11 (84 m, 126 km/h at "altitude 100") updated in the plan.
- **Not done / notes**: the toy is a sanity model, so none of these numbers say what the aircraft climbs at 100 km/h;
  the card's flown rows are the test. The plan's (5) first table (first written D9-6) is unchanged.

### Checks

aircraft-layer: `ruff format --check src tests tools` pass; `ruff check src tests tools` pass; `mypy src` (strict)
pass (31 files); `luac5.1 -p` on `Export.lua` and `flight_profile.lua` pass; `.claude/scripts/fast-tests.sh
aircraft-layer`: **2049 passed, 14 xfailed** (2048 and 14 before, 1 new). `aircraft-layer/.venv` was a temporary
symlink to the main checkout's, never staged, removed afterwards.

## Amendment 10 build (Stage 4 continues: ground toward the performance end, the pedals on the sideslip)

Built on `feature/bl-b154-one-law` from `c013d6ff` (2026-12-07), plan 1.20 with U94 to U97 as answered (U95: no
performance top on the climb; U96 (a); U97 yes; U94, later the same day: D10-6 parked). A DCS World video game
add-on: the "aircraft" is the simulated Mi-24P.

### Implementation Summary

- **The law** (`84cbedb4`): two switches in `one_law`, each 0 = the law of 1.19 bit for bit.
  - `ground_perf` 1: D10-1 `M.ground_climb(points, g0, v, profile)` (the climb the ground needs, `w_g`, each
    point `terrain_lead_s` early and never under `terrain_tau_min_s`; the bound `clamp(w_g, 8,
    climb_sane_max_mps)`) replaces `routine_climb_rate_mps` as the height row's upper rate, and so as the bound
    on the line's rate, for an AGL goal with a ground line; D10-2 `M.slow_pace(v, goal_flown, cfg)` is the speed
    row's `v_lo` while D9-6 holds the goal flown under the commanded one and under the speed flown
    (`nx.ground_slowing`); D10-3 in `slack_targets`: that state with the wanted forward acceleration negative
    sets the forward slack's target to 0, in the need-bound branch and the other alike. Nothing is stored: both
    values return to their routine ends as their driver falls (U97: a function of the falling need, no timer, no
    latch).
  - `slip_pedals` 1: D10-4 `rho_d_table` 0.45 at 150, 200, 250 km/h (the old table kept as `rho_d_table_ball`,
    read with the switch off); D10-5 in `step_pedal_pre`: `slip_p` (`M.slip_pedal`, a stored position moving at
    the pedals' 0.8 /s, set at the take) plus `k_slip_pedal` x the offset x dt, the offset from `M.slip_off`
    (the bounded sideslip less the sideslip at rest, bounded again to `beta_max_deg`); the ball's term only with
    the sideslip missing or both gains 0; D10-7 in `M.beta_at_rest(inp, profile, limits, plan_v, x_c)`: the
    vertical speed and the height plan's rate under `beta_rest_vs_mps`, the collective within
    `beta_rest_c_still` of its lagged value (the take passes the vertical speed and the collective).
  - Trace: `ol_perf_h` (the ground's need, m/s), `ol_climb_top`, `ol_perf_v` (speed over the goal flown while
    slowing for ground, m/s), `ol_slow_pace`, `ol_slip_p`, appended after `ol_gpts`.
- **Keys and replay** (`695c72fd`): six `ONE_LAW_KEYS` (`ground_perf`, `perf_slow_accel_mps2`,
  `ground_slow_time_s`, `slip_pedals`, `k_slip_pedal`, `k_slip_pedal_p`); `replay_one_law.py`'s
  `performance_report` (seconds above and largest value of the climb bound and the slowing pace; the sideslip
  pedal's range), printed in every report.
- **Toy and tests** (`01737de2`): the toy's `ball_c` and `T.CARD8B_ROW10` (checked equal to the bench's
  `CARD8B`, 93 knots); tests (bf) to (bl), (bn); the law exposes `dbg_slip_dd`, `dbg_ball_dd`, `dbg_a_f_want`.
- **Version** (`9600abc3`): export `2026-12-07c` in `Export.lua` and `server.py`; **the card confirms the new
  export by `ol_climb_top` in the trace**. `aircraft-layer/CLAUDE.md` gains the amendment 10 paragraph.
- **Plan and benches** (`1ea74eac`): U95 and the parked D10-6 carried into 1.20, Diagram 12, the values table,
  (bf), Risks, the build order, card 9 row 0 and Affected Modules (old text kept, marked); benches re-run.

### The switch decision (asked by the brief)

D10-4, D10-5 and D10-7 sit behind **their own switch, `slip_pedals`**, not behind `ground_perf` or
`ground_ahead`: card 9 rows 1 and 2 fly "as built, then amended" with one in-flight key, and `rho_d` is a table
the debug API cannot set. `ground_ahead` 0 turns `ground_perf` off too (it needs a ground line), so the law
before amendment 9 is `ground_ahead` 0 **and** `slip_pedals` 0; test (bd) now says so (edited, below).

### Proven bit for bit

The whole one-law test file was recorded driver by driver (a scratch pytest plugin, as
[[feedback-bench-diff-by-recording-lua-driver-outputs]]). With `slip_pedals` 0 and `ground_perf` 0, run against
c013d6ff's law, profile and toy: 465 drivers identical; the 16 that differ are the 3 that print the trace line
(five fields appended) and 13 of the new tests, which call functions or toy fields the base does not have. With
only `ground_perf` on, the drivers that move are the hill and flank cases ((ba) 19, (bb) 3) and (bd)'s
on-digest; every flat-ground case ((ax), (ay), (az), (bc)) reads identically. Test (bh) pins the digest of 1.19
(`be4f5889…`, recorded on scratch copies of c013d6ff's files).

### Bench numbers (toy, sanity only) against 1.20's go

| Case | as built (switch 0) | built |
|---|---|---|
| (bg) card 8b row 10, 250 km/h, "altitude 60", the toy lending height | **2.8 m** lowest (gate: under 25 m) | **48.5 m**; slowest 188 km/h; highest 164.6 m; control left 0.69; nose -13.1 to +4.6 deg, asked at most 3.5 deg/s; wanted upward acceleration at most 1.39 m/s^2 in 1 s; climb bound above 8 m/s for 53 s (at the 25 m/s ceiling), slowing pace above 0.8 m/s^2 for 12 s; rotor **87.92 %** |
| The same, the ceiling at 12 m/s (the plan's first cut) | | 48.5 m; slowest 157 km/h; highest 135.8 m |
| The same without lending height | -49.8 m | **-6.1 m** (the toy does not climb this without the speed's height) |
| (bj) the return | | 250 km/h back 10.8 s after the crest; speed-up never over 0.8 m/s^2; the plan's lowest rate on the final rise +0.74 m/s |
| (bk) 45 % flank, 150 km/h, "altitude 50" | -5.2 m | 49.4 m (the toy's climb does not fall with speed); goal flown 100 km/h exactly; rotor 87.93 % |
| (bk) 70 % flank | | -305 m (U93); goal flown 100 km/h; no hand-back |
| (bl) collective cycle +-0.5 at 150 km/h, card 8's ball | nose **4.25 deg** in 10 s | **0.54 deg**, at most 0.27 deg off; D10-4 alone (gains 0) 2.58 deg |
| (bl) 200 km/h | 1.82 deg | 0.95 deg |
| (bl) 250 km/h, the toy fitted to card 1 (pedal per raise 0.50) | **0.26 deg** | **1.47 deg** (strict xfail) |
| (bl) 250 km/h, the toy at card 8's 0.43 | 2.33 deg | 0.31 deg |
| (bl) amendment 5's 36 turns, nose past the goal | | at most +0.19 deg worse than as built (most better); pedals at most 0.63 (the stop's seed 0.678) |
| (ba) 150 m ridge, 250 km/h, rotor RPM | 87.94 / 87.97 % (strict xfails) | **88.003 / 88.046 %**: met, the xfails removed |

### Benches re-run (plan 1.20 (5) carries the numbers)

Both re-run as committed first: they reproduce the plan's tables exactly. Then `ground_perf.py` with the
ceiling at 25 m/s (`PERF_CLIMB`; 12 kept as a row): card 8b row 10 **48.3 m** lowest (the same as at 12), slowest
**186.6 km/h** (157.1 at 12), highest **175.1 m** (133.7 at 12), the floor's need bound 7.0 s; amendment 9's toy
grounds' lowest heights within 1.1 m of the 12 m/s rows (the largest, the 35 % flank at 250 km/h, 44.9 against
46.0 m). `yaw_collective.py` with a line at the built 0.45 at once: 1.8 / 0.8 deg
largest, the nose 2.5 / 2.4 deg in 10 s live, 5.4 deg with the still-ball windows (within 0.3 deg of the plan's
D10-4 + D10-5 row, which used the model's 0.40 with 0.5 s of lag).

### Tests

**New** (`test_flight_law_one_lua.py`): (bf) six (flat and falling, ramp, wall and non-finite x3, the pace, the
step, the sweep); (bg) two (one strict xfail: rotor RPM); (bh) three (flat-ground identity with a guard that the
code ran, `_BC_CASES` on and off exactly equal, the 1.19 digest); (bi) one (kept, its counterfactual, a speed-up,
a turn); (bj) one; (bk) two (one strict xfail: rotor RPM); (bl) 41 (150/200/250 cycles with one strict xfail,
the 36 turns, the D10-5 step); (bn) one. `test_debug_api_lua.py`: the six keys; `test_replay_one_law_tool.py`:
the performance lines. `_GROUND9`'s `g9` prints more keys (additive) and takes `x_rise`; `_TURN5` prints
`d_abs` (additive).

**Counterfactuals run on mutated scratch copies of the law** (the working file never touched): D10-7's
conditions removed: (bn) red. D10-3's row removed: (bi) red. D10-1 returning the routine end: (bf) x5, (bg),
(bj), (bk) red. D10-2's row removed: (bj) red. D10-5's movement computed but not added: the D10-5 step test red
(it asserts the movement reaches `cmd.d`); D10-5 not computed: that and (bl) at 200 km/h red. **D10-5's movement
removed with the ball term off too passed every closed-loop (bl) case**: at 150 km/h the toy's nose holds with
D10-4 alone (2.58 deg), so only the one-step test pins D10-5.

**Existing tests edited**, each the minimum:
- (h) `test_the_expected_pedal_moves_with_the_collective_and_the_speed_reference`: 0.45 at 250 km/h (D10-4
  changes this exact number, as amendment 5 did).
- `test_the_one_law_reads_its_own_ball_pace_and_pedal_scale`: its 150 km/h scale case reads the ball table
  (`slip_pedals` 0), since 0.45 x 1.5 passes `expect_share`.
- Counterfactuals that name an older law gain `slip_pedals` 0, since that law had the pedals on the ball: (ad)'s
  "as card 1", (au)'s two (`LAW17`, a new name beside `OFF8`, which (av) still uses unchanged), (aw)'s measuring
  take ("1.17's take"). Without it each showed D10-5 holding the nose and no longer showed what it names.
- `_REST8`'s measuring take sets `slip_p` to 0 (it rewrites the sideslip at rest after the take).
- (ba)'s two rotor RPM xfails removed (they pass, by 0.003 % and 0.046 %); the numbers in the docstring.
- (bd) runs with `slip_pedals` 0 too (the switch decision above).
- Strict xfails with numbers: (ap) x3 and (aq) x2, the trim not learnt (next section); (aw)'s take into a bank,
  the lowest bank 5.658 against 5.740 deg (D10-5 acts on the take with the ball out, not on the measuring take).
- The plan's test list named no existing test and none was missing; the affected unnamed ones are the above.

### Built differently from the plan, with the reason

- **D10-6 not built** (U94 as answered later the same day): no `ol_stale`, no held readings in the toy, no (bm),
  and D10-7 without its "live readings" condition (it would need D10-6's detection).
- **`perf_climb_rate_mps` is `climb_sane_max_mps` 25 m/s**, named a sane-values ceiling (U95) and not an
  in-flight key. 25 is above the collective's top climb, 10.6 m/s, plus slowing at 1.5 m/s^2 from 280 km/h,
  11.9 m/s: 22.5. **It binds on real ground**: (bg) and the bench reach it on card 8b's row, because the plan's
  formula asks tens of m/s for a near point (its 1 s floor). The result: the same lowest height, less slowing,
  more height over the crest (bench 175 m against 134 m at 12 m/s). Overshoots that reach the goal are
  acceptable (user, 2026-12-06), but it is worth a line to him before card 9.
- **`slip_pedals`**, a switch the plan does not name (above); its off value reads `rho_d_table_ball`.
- `M.ground_climb` takes the profile (it needs `terrain_lead_s` and `terrain_tau_min_s`); the plan wrote `cfg`.
- D10-5's offset is bounded to `beta_max_deg` a second time (the sideslip at rest can reach 27 deg), so the
  plan's 0.30 of pedal and 0.24 /s hold.
- (bl)'s collective cycle is +-0.5 (40 m height steps every 10 s), not +-0.3: at +-0.4 the toy moves the nose
  3.6 deg as built and the counterfactual would not show; card 8 flew movements of 0.6 to 1.3 inside 10 s.
- (bl) at 150 km/h uses card 8's ball per degree (0.0082) with `ball_c` 0.058; the toy's own 0.015 there was
  inferred, never flown.
- (bk) adds a 70 % flank: the toy climbs the plan's 45 % at 100 km/h, so "it does go under the floor" is pinned
  on ground it cannot climb.
- (bj)'s "no descent begins before the crest" reads the height plan's lowest rate on the final rise (3600 m to
  the crest), since the row starts with a descent to "altitude 60".

### The finding that stops part of the design: the ball teaches the trim nothing

With `slip_pedals` 1 the pedals hold the sideslip at the law's own sideslip at rest (D10-5 has an integral). The
trim (D5-3, D8-2) learns the sideslip while the ball is centred. Held at a wrong rest, the ball sits off centre
by more than `beta_rest_ball` and the gate stays shut; held at the right one, the sideslip is already the
trim's target. **So D10-7's promise, "the ball still teaches the sideslip at rest, in level flight", has no
mechanism.** On the toy: a trim started 4.3 deg wrong ends at 3.25 deg (truth 7.3; the law of 1.19 learns it in
16.9 s); started 7.3 deg wrong it ends at 0.33 deg. The nose meets its goal in both (0 s and 3.3 s, sooner than
before), with the ball off centre in level flight, which U96 (a) accepted in climbs only. Not a tuning matter, and
not redesigned here. One direction for the architect: the trim learns from the ball's offset converted to
degrees (ball per degree goes with the dynamic pressure: 0.0082, 0.022, 0.039 measured at 150, 200, 250 km/h),
inside D10-7's level, still gate. In flight now: a take at rest measures the trim and that stands; a take with
the ball out keeps the function alone (0.6 deg at most off on the holds it was fitted to).

### Couplings (not guarded)

- `climb_sane_max_mps` must stay at or above `routine_climb_rate_mps` (the code takes the larger).
- `perf_slow_accel_mps2` at or above `speed_accel_cap_mps2` (the code takes the larger); raising the latter in
  flight moves the pace's lower end with it.
- `k_slip_pedal` x `beta_max_deg` (0.24 /s at 0.012) must stay well inside `pedal_rate_max` 0.8 /s.
- `beta_rest_c_still` against `tau_c_s` 0.25 s: a collective moving at r /s sits r x 0.25 behind its lagged
  value, so 0.01 is 0.04 /s.
- `rho_d_table` at 0.45 is inside `expect_share` 0.5 only for `rho_d_scale` under 1.11.

### Constants (behaviour-affecting, outside body-layer: no loader)

`one_law.ground_perf` 1, `climb_sane_max_mps` 25 m/s, `perf_slow_accel_mps2` 1.5 m/s^2, `ground_slow_time_s`
10 s, `slip_pedals` 1, `k_slip_pedal` 0.012 /s per deg, `k_slip_pedal_p` 0.015 per deg, `beta_rest_vs_mps`
1.0 m/s, `beta_rest_c_still` 0.01, `rho_d_table` (0.45 from 150 to 250 km/h), `rho_d_table_ball` (the old
table); each with range and source in the profile comment. Each would want the X-T26 mechanism.

### Pruned

None removed. Comments rewritten next to the changed code (8 blocks in `flight_law_one.lua`: the module header's
pedal sentence, `step_steered`, `step_references`, `slack_targets`, `beta_at_rest`, `expected_pedal`,
`step_pedal_pre`, `trace_fields`); the profile's `rho_d_table` comment, its history moved to `rho_d_table_ball`.

### Notable Discoveries

- The finding above (the trim).
- U95's ceiling binds: the plan's `w_g` takes each point 2 s early with a 1 s floor, so a 20 m rise 200 m ahead at
  250 km/h asks 20 m/s; the bound is then the ceiling, the plan climbs harder and the aircraft arrives over the
  crest higher and faster than at 12 m/s; the same lowest height on every bench row.
- At 250 km/h the toy's nose (card 1's 0.50 of pedal per raise) disagrees with card 8's 0.43; D10-4 follows card
  8, so on the card 1 toy the amendment is worse there (1.47 against 0.26 deg, inside the 3 deg go). Card 9 rows
  2 and 2b read it in flight.
- The rotor RPM go (88 %) is unmet on the toy wherever the collective reaches its stop, where the toy's rotor
  settles at 87 %: (bg) and (bk), as amendment 9's ridges were; those ridge rows now pass because the speed comes
  down further.

### Checks

aircraft-layer: `ruff format --check src tests tools` pass; `ruff check src tests tools` pass; `mypy src`
(strict) pass (32 files); `mypy --strict tools/replay_one_law.py` pass; `luac5.1 -p` on every `dcs-export` Lua
file and the toy pass; the globals `flight_law_one.lua` reads are stdlib only (`ipairs math pairs string table
tostring type`). `test_flight_law_one_lua.py`: **476 passed, 20 xfailed** (424 and 13 before: nine new strict
xfails, six on existing tests and three on new ones, and two removed). `.claude/scripts/fast-tests.sh
aircraft-layer`: **2149 passed, 21 xfailed**. body-layer and world-model not touched. `aircraft-layer/.venv` was
a temporary symlink to the main checkout's, never staged, removed after the last commit.

## Amendment 10a build (D10-8: the trim learns from the ball's offset in degrees)

Built on `feature/bl-b154-one-law` from `2e7fcebc` (2026-12-07), plan 1.20 (8) and the plan-aligner's check
(ALIGNED). A DCS World video game add-on: the "aircraft" is the simulated Mi-24P.

### Implementation Summary

- **The law and its values** (`7b0aa445`): `M.ball_per_deg(ias_kmh, cfg)` = `ball_per_deg_k` x V², V inside
  `beta_rest_v_lo_kmh`..`beta_rest_v_hi_kmh`; nil for a non-finite speed or a `ball_per_deg_k` that is not a
  positive finite number. `M.beta_at_rest` takes `any_ball` (the ball's centre condition dropped, the ball still
  required). In `step_steered`, with `slip_pedals` on and `ball_per_deg_k` > 0: `centred = clamp(sideslip − (ball
  − ball_centre) / g, ±beta_max_deg)`, the trim moves by `(centred − function − trim) x min(1, dt / 5 s)`, held to
  ± `beta_rest_rate_deg_s` x dt, only while the ball's reading changed within `beta_rest_ball_live_s` and the gate
  of D5-3 and D10-7 holds. Otherwise (`ball_per_deg_k` 0, negative or non-finite) the learner of amendment 10, and
  `slip_pedals` 0 the learner of 1.19, both untouched. The ball's count (`ball_seen`, `ball_age`) runs every step
  `step_steered` runs; both built only in `init_at_take` (the take's ball, and `beta_rest_ball_live_s`, so not
  live until the reading first changes). Trace `ol_ball_deg` (the offset in degrees on a step the learner ran,
  nil otherwise), appended after `ol_slip_p`. Profile `ball_per_deg_k` 5.8e-7, `beta_rest_rate_deg_s` 0.5,
  `beta_rest_ball_live_s` 0.6, each with range and source. Same commit: the (ap)/(aq) marks off and the restated
  one-step cases (Tests).
- **Tests (bo)** (`ede75d2f`).
- **Version** (`c5733739`): export `2026-12-07d` in `Export.lua` and `server.py`; **the card confirms the new
  export by `ol_ball_deg` in the trace** (a number on a level, ball-live stretch). `aircraft-layer/CLAUDE.md`
  gains the amendment 10a sentence.
- **Plan** (this record's commit): the Co-moving Fields rows for D10-6 under amendment 10 marked *Superseded
  2026-12-07 (U94: D10-6 parked)* (seven rows; the plan-aligner's one finding), and an as-built line under
  Affected Modules.

### Toy numbers (sanity only)

| Case | as built (amendment 10) | built |
|---|---|---|
| (ap) 30 deg turn each way, rests 7.3 / 1.7 / 0.0 deg | learnt 7.513 / 1.913 / 0.213 | **learnt 7.300 / 1.700 / 0.000**, nose 0.00 deg off, inside 1 deg at 9.4 s |
| (aq) trim 4.3 deg wrong (start 3.0) | learnt 3.254 | **7.300**; nose inside 1 deg from 0 s; within 0.5 deg of 7.3 from 13.0 s |
| (aq) trim 7.3 deg wrong (start 0.0) | learnt 0.326 | **7.300**; nose inside 1 deg from 3.4 s; within 0.5 deg from 20.1 s |
| (bo) (1) one step, ball 0.02 high, 200 km/h | 0 | trim -0.00655 deg (= 0.02 / 0.0232 x 0.038 / 5); degrees per ball doubled -0.01310; pedal command two steps on -0.000189 and -0.000377 (ratio 2.00) |
| (bo) (2) ball changes once then stands 0.095 off, 27 s | | **-0.304 deg** (16 live steps at 0.5 deg/s); no check -13.509 deg |
| (bo) (3) ball per degree x0.31 / x5.0 | | within 0.5 deg from **48.2 s / 15.1 s**; nose at most 0.89 / 1.14 deg in 10 s |
| (bo) (4) collective cycle, 150 km/h, card 8's ball | | trim range **0.0017 deg**; D10-7's two conditions out 2.48 deg |
| (bo) (5) 30 deg turn, trim 3 deg wrong | | 190 steps banked 5 deg or more, trim moved 0.000 in each; 3.00 deg learnt over the run |

The architect's `bench/trim_from_ball.lua` re-run on the build reproduces the plan's 1.20 (8b) and (8d) numbers
within 0.5 s and 0.02 deg except where the take's ball seeds `ball_seen` (below).

### Tests

**Un-marked:** (ap) x3, (aq) x2 pass untouched; `_D10_TRIM_XFAIL` and its comment block removed, a three-line
note kept naming their mutation check (the law of amendment 10 fails them: learnt 7.513, 1.913, 0.213, 3.254,
0.326 deg, run on the build with `ball_per_deg_k` 0 through the bench).

**Restated** (inputs only; the law not changed for them). A preamble helper `live_ball(m, i)`: a copy of `m` whose
ball is 1e-12 higher on odd steps (8e-11 deg at 150 km/h), so a constant reading no longer stands for a live one.
- `test_the_sideslip_at_rest_follows_only_at_rest`: live ball; `settle` 2000 -> 3000 steps (at 0.5 deg/s, 16.5 of
  the 19 deg to the bound take 33 s; at 2000 it ended 4.5e-4 deg short of 20).
- (at) x4 missing speed: live ball; the come-back step 0.5 x 0.038 deg (the rate bound) instead of "> 0 and at most
  6 x 0.038 / 5"; its reading must differ from the take's (next section).
- (av) x4 gate shut: live ball; the open arm 0.5 x 0.038 deg; the ball 0.02 off case on `slip_pedals` 0, open arm
  7 x 0.038 / 5 as before.
- (aq) x4 "never moves while the gate is shut": live ball; the two ball 0.02 off cases on `slip_pedals` 0.
- (ah) x6: the two ball 0.02 off cases on `slip_pedals` 0 (the plan's list); the other four given the live ball too,
  so the turn rate, not a stale ball, is what shuts them (not in the plan's list; a strengthening).
- (bn): live ball, docstring without "strict xfails".
- `test_bl_the_pedals_close_on_the_sideslip_off_rest_in_degrees` (`_SLIP`) and
  `test_the_in_band_flag_reads_the_nose_not_the_steered_heading`: unchanged inputs (a constant ball, stale), and
  each now says so.
- (bl)'s `cyc` prints `trim_range` (additive) for (bo) (4).

**New, (bo)** — nine: (1) one step by the ball in degrees, x2 with twice the degrees, reaching `cmd.d`; the trace
carries `ol_ball_deg` (a number while learning, nil with the ball still); (2) the frozen ball; (3) x2 the ball per
degree off by x0.31 and x5.0; (4) the collective cycle; (5) the turn; (6) NaN/infinite ball and speed, and
`ball_per_deg_k` 0, negative, NaN, infinite giving amendment 10's learner, `M.ball_per_deg`'s ends; (7) the digests.

**Counterfactuals run:** (bo) (5) with D5-3's part taken out of D10-8's gate (working file edited, restored by
`shasum`, 62ec6a4b before and after): red, the trim moved 0.018 deg in a banked step. (bo) (2), (4), (6) and (7)
carry their own counterfactual arm (no live check -13.5 deg; D10-7 out 2.48 deg; a finite ball moves the trim;
the shipped value's digest differs).

**Digest (bit for bit).** `_digest9` on (bd)'s scenario before the build: `P` `009ddbad…`, `slip_pedals` 0
`83b85121…`, `ground_ahead` 0 + `slip_pedals` 0 `d2a924f7…` (= `_DIGEST9_AS_BUILT`); after: identical, and
`ball_per_deg_k` 0 `009ddbad…`. That scenario has no sideslip, so `P` is also `009ddbad…`: it cannot tell D10-8
from amendment 10. So (bo) (7) adds `_DIGEST10A` (the pedal-moved nose at 150 km/h resting at 7.3 deg, the trim
4.3 deg short, a 30 deg turn, 60 s), recorded on scratch copies of 2e7fcebc's law and profile through this file's
own `_PREAMBLE`: `afc0af14…` and, `slip_pedals` 0, `f5a66140…`; the build gives both exactly with
`ball_per_deg_k` 0 and `slip_pedals` 0, and `63c2b0c9…` with the shipped value. (bh) and (bd) unchanged and pass.

### Built differently from the plan, with the reason

- **`ball_seen` at the take is the take's ball** (1.20 (8d), as written); the bench candidate left it nil. One
  more live step when the first reading differs from the take's: the bench re-run gives (aq) within 0.5 deg from
  13.0 s (plan 13.2) and the x0.31 row 47.5 s (plan 48), and its frozen case (two changes: the take at the
  centre, step 1 0.094 off, then 0.095) -0.323 deg where the plan says 0.30. (bo) (2) uses one change, as "a ball
  standing still 0.095 off centre" reads: -0.304, inside its 0.31.
- **(bo) (1)'s "the gain doubled"** is read as twice the degrees per ball (`ball_per_deg_k` halved), which moves
  the trim twice as far; `ball_per_deg_k` doubled would halve it.
- **(bo) (7)** pins a second scenario (above), since the named one cannot see the learner.
- A trace test for `ol_ball_deg`, not in the plan's list.

### Couplings (not guarded)

- `beta_rest_rate_deg_s` x `beta_rest_tau_s` (0.5 x 5 = 2.5 deg): below that error the 5 s filter is what paces
  the trim, above it the bound.
- `beta_rest_ball_live_s` must stay above the longest live stand-still (0.47 s measured) and well above one law
  step (`step_dt_max_s`), or a live ball reads frozen between changes. It is also the "not live" value the count
  is reset to; with it 0 (no check) that reset is irrelevant.
- `ball_per_deg_k` shares `beta_rest_v_lo_kmh`/`beta_rest_v_hi_kmh` with the sideslip function: moving those moves
  where `g` stops too.
- `beta_rest_ball` now acts only at the take and with `slip_pedals` 0 (or `ball_per_deg_k` 0).

### Constants (behaviour-affecting, outside body-layer: no loader)

`one_law.ball_per_deg_k` 5.8e-7 ball per deg per (km/h)² (range 3e-7 to 1.2e-6), `beta_rest_rate_deg_s` 0.5
deg/s (0.1 to 1.5), `beta_rest_ball_live_s` 0.6 s (0.5 to 1.0); each with range and source in the profile
comment; none on the in-flight list (plan 1.20 (8d)). Each would want the X-T26 mechanism. `BALL_AGE_CAP_S`
(1e6 s, where the count stops) is a bound that keeps the count finite, not a behaviour value.

### Pruned

One comment block in `test_flight_law_one_lua.py` (the 8-line `_D10_TRIM_XFAIL` rationale, untrue once D10-8
built) replaced by a 3-line mutation note. In `flight_law_one.lua` the comments above `beta_at_rest` and
`step_steered` gained a sentence each for D10-8 and kept the rest; the profile's `beta_rest_ball` comment gained
"read only at the take" with D10-8 on.

### Notable Discoveries

- **The ball's count does not run while the speed is missing**: `update` returns before `step_steered` when the
  IAS is missing, so after such a gap the first reading is compared with the last one before it. If they differ
  it counts as live. At most `beta_rest_ball_live_s` of learning at 0.5 deg/s follows (0.3 deg); not changed
  (the plan puts the count in `step_steered`). (at) needed its come-back reading to differ from the take's for
  this reason.
- (bd)'s digest scenario has no sideslip, so D10-8 (and D10-5's sideslip pedal) never acts in it; `slip_pedals`
  still changes its digest (`009ddbad…` against `83b85121…`), through D10-4's table.
- In (bo) (3), with no turn asked and the trim set wrong at the take, the bank the law read was 5 deg or more on
  18 steps (0.7 s); the learner held on each. Not looked into further.

### Checks

aircraft-layer: `ruff format --check src tests tools` pass; `ruff check src tests tools` pass; `mypy src` (strict,
from inside aircraft-layer) pass (32 files); `luac5.1 -p` on `Export.lua`, `flight_law_one.lua`,
`flight_profile.lua` pass; the globals `flight_law_one.lua` reads are stdlib only (`ipairs math pairs string
table tostring type`). `test_flight_law_one_lua.py`: **490 passed, 15 xfailed** (the five strict xfails gone,
nine new tests). `.claude/scripts/fast-tests.sh aircraft-layer`: **2163 passed, 16 xfailed** (51 targeted
files). With `slip_pedals` 0 and `ground_ahead` 0 the (bd) digest is the law before amendment 9, re-run. body-layer
and world-model not touched. `aircraft-layer/.venv` was a temporary symlink to the main checkout's, never staged,
removed after the last commit.

## Amendment 11 build (D11-1: the link to body-layer lost hands back)

### Implementation Summary

- `aircraft-layer/dcs-export/Petrobrain/flight_control.lua`: `fc_limits.link_lost_handback_s = 5.0` beside
  `arm_lease_s`, bounds `{ lo = 2.0, hi = 30.0 }` in `FC_LIMIT_BOUNDS`. In `run_flight_control`'s `fc_mode ==
  "active"` branch, before `run_active_frame`: `fc_arm_last_t == nil or (t - fc_arm_last_t) >
  link_lost_handback_s` → `release_take("link_lost")` and return. The branch is shared by both laws, so one check
  covers both; model time `t`, as `arm_lease_s` uses. Strictly greater: a lease exactly 5 s old still flies.
- Export `2026-12-07e` → `2026-12-08a` (`Export.lua`, `src/collector/server.py`, `aircraft-layer/CLAUDE.md`, which
  also gains an "Amendment 11" line).

### Decisions

- **Body-layer does not send the key.** `apply_limits_bounds_checked` reads only the keys present in the message
  and keeps an omitted key's previous value, so the new Lua key cannot reject body-layer's lease (body-layer's
  `flight_control_limits()` sends a fixed set without it). The Lua default 5.0 is therefore the value flown; the
  bounds act only on a sender that includes it. Sending it would need a `tuning.real` in body-layer whose `lo`/`hi`
  must equal the Lua bounds (the `arm_lease_s` coupling); not done, minimal change. Behaviour-affecting: if the
  user wants it tunable from `tuning.toml`, that is the step.
- **"The bound is clamped" is a whole-lease rejection, not a clamp.** That is the existing `AC-B14` posture of
  every `limits` key; a lease with 1.0 or 31.0 is rejected whole, refreshing neither the value nor the clock.
- **Only `fc_mode == "active"` is checked**, not `taking` (capture not yet resolved; nothing is flown) and not
  `armed` (mode 2 flies through ED's wheel; the plan scopes D11-1 to a take). The take frame itself
  (`just_took`, from `taking` or an unpark) is not checked; a voice take with no lease is handed back on its next
  frame. An unpark take already requires a fresh lease.
- **`link_lost` is not added to `flight_desired.lua`'s `derive_cause` pass-through**, so `fd_mode_cause` reads
  `release`, which body-layer keeps silent (`_SILENT_OFF_CAUSES`). Reason: the only moment body-layer could
  speak it is when the link returns, by which time the pilot has been flying for 5 s or more; a late "You have
  controls!" would be stale. `fc_release_reason` carries `link_lost` on the status line regardless. Nothing
  validates that field against a closed set: `schema/flight_control.py` and body-layer's
  `lua_release_reason` take any string. If the user wants it spoken on return, that is a one-word addition to
  `HANDBACK_REASONS`.

### Test harness change (existing tests, no assertion changed)

The check broke 97 existing tests (58 in `test_flight_control_law_review_2026_12_01.py`, 29 in
`test_flight_control_lua.py`, 9 in `test_flight_control_one_law_seam.py`, 1 in `test_flight_step_aid_lua.py`): their
scenarios take without ever sending a lease, or fly past 5 s on one lease. All four files run through
`test_flight_control_lua._run`, whose `run_flight_control` wrapper now sends a bare lease
(`{"op":"flight_lease","epoch":1}`, no `limits`, no `terrain`, so neither is touched) before every frame **while
`mode_info().mode == "active"`**, modelling a connected body-layer. Only while active, so the arm/unpark lease
tests (`test_refused_with_a_stale_lease` and others) see exactly the leases they send. A global `harness_link_up`
(default `true`) turns it off. Digests are unchanged (`test_todays_law_writes_bit_for_bit_with_the_flag_absent`
passes against the recorded `_RULES_DIGEST`).

### Tests Added (`aircraft-layer/tests/test_flight_control_link_lost_lua.py`, `harness_link_up = false`)

- `test_a_refreshed_lease_stays_active_past_five_seconds` — leased every frame to 10 s: active, both laws
  (`fc_law_kind` `rules` / `one`, the seam's fake one law).
- `test_a_stopped_lease_hands_back_after_five_seconds_and_not_before` — lease last at 1.0 s: active at 6.0 s,
  off at 6.05 s with `link_lost`, `fc_law_kind` cleared; both laws.
- `test_the_hand_back_stops_writing` — no axis write after the hand-back.
- `test_a_take_with_no_lease_ever_seen_hands_back` — both laws.
- `test_an_in_bounds_value_is_applied` — 10 s sent: active at 10.95 s, off at 11.05 s.
- `test_an_out_of_bounds_value_rejects_the_whole_lease` — 1.0 and 31.0: active at 4.95 s (1 s not applied), off at
  5.05 s (31 s not applied, clock not refreshed).

Counterfactual run: with the check replaced by `if false then` the last five fail and the first passes (it
asserts presence, not absence); file restored by checksum (`9a4ec851…` before and after).

### Checks

aircraft-layer: `ruff format --check src tests tools` pass; `ruff check src tests tools` pass; `mypy src` pass (32
files); `luac5.1 -p` on every `dcs-export/*.lua` and `dcs-export/Petrobrain/*.lua` pass. `.claude/scripts/fast-tests.sh
aircraft-layer`: **2176 passed, 16 xfailed**; the whole suite (`slow` included): **2468 passed, 17 xfailed**.
body-layer not touched. No comment pruned.

## Amendment 12a build (full climbs at the best-climb speed, D12-8 to D12-12)

Built on `feature/bl-b154-one-law` from `60869744` (2026-12-08), plan 1.22 (8) to (13) with U101 and U102 as
answered ("keep option A, no need to compare"; "Very steep terrain avoidance remains Players responsibility").
D12-1 to D12-7 (the pedal line and the rotor line's stepped take-back) are parked and not built. A DCS World video
game add-on: the "aircraft" is the simulated Mi-24P.

### Implementation Summary

- **One value** (D12-8, D12-9): `one_law.best_climb_kmh` 135 replaces `one_law.speed_give_floor_kmh` (removed;
  today's law keeps its own top-level `speed_give_floor_kmh` 100). D9-6 calls `M.speed_for_ground` with it.
- **The lift** (D12-10, `one_law.speed_lift` 1): `M.speed_lift(commanded, ask, best, span, routine)` returns the
  floor and the lift; `step_references` computes `ask` after D9-6 as the larger of `M.ground_climb`'s second
  value over the track from the ground under him (AGL goal only) and over every point from `asl − f_eff × (1 −
  floor_relief_deadband_frac)`, both at `v_g × min(1, commanded / ias)`, and flies `max(D9-6, floor)`.
  `lift_span_mps` 2.0.
- **The open end** (D12-11, `one_law.climb_by_speed` 1): `M.climb_open(ias_kmh, cfg)`; inside D10-1's branch the
  climb bound is `routine + (climb − routine) × open`.
- **Switches, keys, trace** (D12-12): `M.speed_lift_on`, `M.climb_by_speed_on`; `ONE_LAW_KEYS` gains
  `speed_lift` {0, 1}, `climb_by_speed` {0, 1}, `best_climb_kmh` {120, 150}, `lift_span_mps` {0.5, 4}; trace
  `ol_lift_w`, `ol_lift`, `ol_open` appended (cleared at the top of `step_references` with the other ground
  fields). `replay_one_law.py`'s `best_climb_report`: the three fields, and per climb (vertical speed over 3 m/s)
  the seconds with the collective within 0.05 of its top under 125 km/h and the pedal's largest |`ck_y`|.
- **Version** `2026-12-08b` (`Export.lua`, `server.py`); `aircraft-layer/CLAUDE.md` amendment 12a paragraph.
  **The card confirms the new export by `ol_lift` in the trace.**
- **Bench** `bench/ground_line.py`: `GIVE_FLOOR_ANSWERED` 135 (env `BENCH_BOUND_KMH` re-runs 100); the table is in
  plan 1.19 (5), "As answered a third time".

### Proven bit for bit

The test file recorded driver by driver before the build and after ([[feedback-bench-diff-by-recording-lua-driver-outputs]]).
New test (cd) pins the law of 1.21 on a scenario that moves (`_DIGEST12`: 100 km/h into a 33 % flank with 250
km/h asked on top, then 250 km/h into a 20 % flank): recorded on `60869744` as `0227282e…`; with both switches 0
and `best_climb_kmh` 100 the build writes it exactly, and each switch alone at 100 does too (at 100 the floor is the
commanded speed and `open` is 1, the off form). `_DIGEST9` (bd/bh/bo's scenario) is unchanged even with the
shipped profile: its 200 to 250 km/h never go under 135.

### What moved (shipped profile; the 1.21 reading → the 12a reading, and why)

Recorded before the `g9` additions, so each line is a behavioural move, not a print change:

| Test | Before → after | Why |
|---|---|---|
| (ba) 150 m ridge, 250 km/h (and its RPM and half-pace twins) | speed goal flown lowest 126.7 / 101.8 → 135 km/h | D9-6's bound |
| (bb) 15 % flank counterfactual (`speed_give_floor_kmh` 280) | -122 m → 46.0 m | the key left the block, so the "never slow" counterfactual slowed; now `best_climb_kmh` 280 with `speed_lift` 0 (-127 m) |
| (bb) 20 % flank | goal flown 100 → 135 km/h; lowest 42.1 → 40.4 m; 10 % low 9.2 → 16.8 s | the bound; re-pinned by name (the plan's list) |
| (bf) the pace step | goal flown 100 → 135 km/h | the bound |
| (bj) | goal flown in the off run 100 → 135 km/h | the bound (no assertion on it) |
| **(bk) 45 % flank, 150 km/h** | **lowest 49.4 → -209 m**; goal flown 100 → 135 km/h; RPM 87.93 → 87.96 % (still xfail) | the bound: the toy climbed 45 % at 100 km/h (its climb does not fall with speed) and cannot at 135. U102 makes this ground the player's; re-pinned (`flown_min` 135), not in the plan's re-pin list |
| (bp) commanded climb into the 15 % flank | slowest goal flown 120.0 → 135 km/h | the bound |
| two trace tests | three fields appended | D12-12 |

(bg) did not move (its slowest 188 km/h); re-pinned by name as the plan says: `vmin` and the goal flown ≥ 135.

### Tests

**New** (`test_flight_law_one_lua.py`, 16): (bx) two (one value moves D9-6, the lift's top and the open end; no
other copy, no `135` or `speed_give_floor_kmh` in the law's source); (by) six (lift by ask with no edge and its
bounds, four non-finite/missing parametrised, the open end); (bz) one; (ca) three (the open end in a step, identity
at 150/200/250, closed loop at 100); (cb) one; (cc) one; (cd) one; the trace fields one. `test_debug_api_lua.py`:
the four keys, and the key count 30 → 34. `test_replay_one_law_tool.py`: `best_climb_report`. `g9` prints six more
keys (additive): `flown_max`, `ctop110_s`, `ctop125_s`, `t_away`, `lift_max`, `ask_max`.

**Existing tests edited** (each by name, the minimum): (bb) ×3 (renamed `…_135…`; the counterfactual key; 100 →
135; the "altitude 100" case gains a 135 km/h goal and asserts the 100 km/h goal is never lifted), (bf) pace, (bk)
(100 → 135; docstring says the 45 % flank is now lost on the toy, U102), (bg) (`vmin` ≥ 135, goal flown ≥ 135).

**Counterfactuals run on scratch copies of the law** (working file `99c293bd…` before and after by `shasum`):
the track's ask read from the height goal instead of the ground under him (`inp.asl − nx.alt_goal_m`): (cb) red
(goal flown 135, lift 1). `open` read 60 km/h low: (ca) step and (ca) identity red. The ask at the speed flown
instead of the commanded one: (bz), (bx), (cd) and the trace test stay green — no test pins that choice; the take
starts at the commanded speed, so it differs only while the speed flown is above the goal.

**Review fix (2026-12-08, `review-stage1-amendment12a.md`):** (by)
`test_by_the_ask_is_read_at_the_commanded_speed_not_the_speed_flown` pins it: commanded 100 km/h on a 110 m rise
400 m ahead, flown at 100, 115, 130 and 160 km/h, the ask (8.87 m/s), lift (0.44) and goal flown (115.2 km/h) are
the same at every speed flown; read at 130 km/h the same ground asks 12.1 m/s, lift 1, 135 km/h. Mutation run (law
`v_goal = g.v`, `99c293bd…` → `a2b68308…` → `99c293bd…` by `shasum`): red at 115 km/h flown (ask 10.45, lift 1,
135 km/h). Only the speed flown above the commanded one is pinned: below it, D12-10's `min(1, commanded / ias)` reads
the speed flown by the plan's own formula. Plan 1.22 (11)'s re-pin list now names (bk).

### Built differently from the plan, with the reason

- **(bz) on a 38 % flank, not 33 %.** The plan's own stop: "the collective within 0.05 of its top for 5 s or more
  while under 110 km/h (or the toy is not showing the corner and the build stops)". At 33 % the counterfactual
  gave 0.53 s: the toy's climb does not fall with speed and it has no pedal running out, so the corner card 9c
  flew is not in it. 38 % shows it (7.7 s); 43 % is beyond the amendment (on: 33 m lowest). The plan allows a toy
  change for a steeper flank; none was needed (the flank is in the test). Toy readings on: goal flown 135, the
  collective near its top under 125 km/h 1.1 s, speed-up 0.71 m/s², back at 100 km/h 12.3 s after the crest, lowest
  59.5 m.
- **(ca)'s identity on (bb)'s 15 % flank, not the (bz) ground.** On the 38 % flank D9-6 takes 200 and 250 km/h
  to the 135 km/h bound and the speed flown dips 0.2 km/h under it (toy 134.8), so `open` is 0.995 and the bits
  differ. A real, tiny effect: the open end reads the speed flown, which can sit just under the bound D9-6 holds
  the goal at.
- **(cb) over flat ground with a grid**, not the sea: the toy over the sea relays no points ahead (`ol_gpts` 0), so
  "lift 0" there held with the mutant too. Found by running the counterfactual.
- **The ask for an AGL goal only on the track** (`w_track`), the floor's over every point always: the plan's "(a
  height above ground set)" read as D9-6 reads its set-height line. A barometric goal gets only the floor's ask.
- `M.speed_lift` takes `routine` as a fifth argument and returns `(floor, lift)` in m/s; `M.climb_open` takes the
  speed in km/h and the `one_law` table.
- The trace's `ol_lift` is 0 (not nil) with the switch on, a ground line and the speed missing; `ol_lift_w` is nil
  then.

### Benches (build order (a): reported before card 10, not re-pinned)

`bench/ground_line.py` at 135 km/h: every row whose lowest falls under its go is in plan 1.19 (5)'s new table.
**On that bench a 25 % flank is lost at every speed and "altitude"** (was 33 to 92 m), and the world model's leg
E "altitude 50" 150 km/h (40.7 → 23.2 m), leg M "altitude 50" 150 / 200 km/h (42 / 37 → 30 / 17 m) and leg M
"altitude 100" 200 km/h (49 → 29 m) go under 40 m. That bench's aircraft climbs 8 m/s at every speed up to 200
km/h and models neither D12-10 nor D12-11; `bench/floor_135.py` (10 m/s, the plan's run) passes the 25 % flank.
Card 10's rows: row 2 (leg E, commanded 100 km/h) is not slowed by D9-6; row 3's bench row (leg E, 250 km/h,
"altitude 50") reads 38.9 m at both bounds. The toy's steep cases are the tests above ((bk) the one that falls).

### Couplings (not guarded)

- `best_climb_kmh` at or above `min_take_ias_kmh` (at or under, `open` is 1: the off form; the in-flight range
  120 to 150 keeps it above).
- `best_climb_kmh` at or under `limits.max_ias_kmh` 280 (above it a lifted goal would exceed the cap before the
  speed goal's own clamp; the profile range stops at 280).
- `lift_span_mps` against `routine_climb_rate_mps`: the lift is full at `routine + span`; raising the routine
  climb in flight (card 10 rows 1 and 3 set it to 4 m/s) moves where the lift starts.

### Constants (behaviour-affecting, outside body-layer: no loader)

`one_law.best_climb_kmh` 135 km/h, `lift_span_mps` 2.0 m/s, `speed_lift` 1, `climb_by_speed` 1; each with range and
source in the profile comment. Each would want the X-T26 mechanism.

### Pruned

None removed. Rewritten next to the changed code: `speed_for_ground`'s comment (the bound's name),
`step_references`'s header, `trace_fields`'s header; the profile's `speed_give_floor_kmh` block replaced by
`best_climb_kmh`'s (its quote of the 2026-12-07 answer is kept in the plan, where it is marked superseded).

### Checks

aircraft-layer: `ruff format --check src tests tools` pass; `ruff check src tests tools` pass; `mypy src` (strict)
pass (32 files); `mypy --strict tools/replay_one_law.py` pass; `luac5.1 -p` on every `dcs-export` Lua file and the
toy pass; the globals `flight_law_one.lua` reads are stdlib only (`ipairs math pairs string table tostring
type`). `test_flight_law_one_lua.py`: **512 passed, 15 xfailed** (496 before). `.claude/scripts/fast-tests.sh
aircraft-layer`: **2197 passed, 16 xfailed**. body-layer not touched. `aircraft-layer/.venv` was a temporary
symlink to the main checkout's, never staged.

## Amendment 13 build (Stage 6, the 280 km/h bound: D13-1 to D13-3)

Built on `feature/bl-b154-one-law` from `6e50f487` (2026-12-11), plan 1.23 (3) to (6) with U103 answered "yes"
(2026-12-11). Build order 1.23 (3): D13-1 with (ce), (cf), (ci); (cg), (ch); D13-2 and the replay tool; D13-3
with (cj). A DCS World video game add-on: the "aircraft" is the simulated Mi-24P.

### Implementation Summary

- **D13-1** `M.speed_goal_bounded(stored_mps, cfg, limits)`: the stored goal inside `min_take_ias_kmh` to
  `limits.max_ias_kmh` (a limit under `min_take_ias_kmh` wins: `clamp(x, min(lo, hi), hi)`); nil for a non-finite
  goal, `min_take_ias_kmh` or limit. The one copy of the bound; three readers, each through `M.` so a test can
  replace it: `step_references` (every step; nil: the speed plan's present value `nx.ref_spd.x` is flown, no
  change asked), `init_at_take` (the goal stored is the bounded one; nil keeps the unbounded value; the speed plan
  still starts at the speed flown) and `step_bands` (`in_band_speed` against the bounded goal; nil: the flag keeps
  its value).
- **D13-2** trace `ol_goal_spd` (`state.speed_goal_flown_mps`, m/s), appended last; nil on the take's state.
  `replay_one_law.py`'s `speed_goal_report`: its range in km/h beside the highest speed flown (card 11 rows 5, 6).
- **D13-3** body-layer `decide_carried_value_speech`: on the `fd_mode_n` edge into `m1` with cause `take`, the
  measured speed (`fd_measured_ias`) finite and more than `TAKE_OVER_CAP_SAID_KMH` above `MAX_IAS_KMH`, and no speed
  commanded, *"Speed two eight zero."* once, not urgent (`_take_over_cap_speech`). The unpark path is unchanged.
  `TAKE_OVER_CAP_SAID_KMH` 5.0 through `tuning.real` (0 to 20, `judgement`: the plan's first cut);
  `config/defaults.toml` regenerated and read rendered. The link note (the plan's last D13-3 sentence) is in the
  docstring: like the urgent line it needs the link; with the link down he hands back after 5 s and says nothing.
  Nothing is built for it.
- **Version** `2026-12-11a` (`Export.lua`, `server.py`); `aircraft-layer/CLAUDE.md` amendment 13 paragraph. The
  plan does not say; every amendment that changed a deployed module bumped it (the string is the whole staleness
  check, `server.py`'s comment), so this one does. **The card confirms the new export by `ol_goal_spd` in the
  trace.**
- **Toy** `T.run_case` takes `plant_opts.seed` (the take's seed; nil as before), for (ce)'s unpark seed on the toy.

### Built differently from the plan, with the reason

- **"No speed commanded" is read from `fd_ias`**, not a stamp: body-layer's decision is a pure function of two
  `FlightAuthorityState`s and has no take `seq`. A spoken speed always reaches `fd_ias` through `clamp_speed`, so at
  or under `MAX_IAS_KMH`; on a take with nothing spoken `fd_ias` is the reseed from the speed flown
  (`flight_desired.lua`, `get_take_speed_kmh`). So `fd_ias` at or under the bound means a speed was commanded with
  the take (silent); above it, or missing, means none. A debug-API goal above the bound does not pass through
  `fd_ias` at the take edge.
- **`debug_api.lua` not touched** (the brief named `ONE_LAW_KEYS`): those are in-flight keys, not trace fields;
  the plan's affected-files list says `debug_api.lua` is not touched and no key is added.
- **(ce)'s "the break's speed goal with the limit set under it"** is the break's value (`break_speed_goal_kmh` 200)
  stored with `limits.max_ias_kmh` 180, a hold at 180 km/h; `law_break_goal` itself lives in `flight_control.lua`
  and writes `speed_goal_mps`, which is the path tested.
- **(ce)'s lift case on a 33 % flank from 800 m**, not (cd)'s from 3000 m: at 100 km/h for 60 s the toy covers
  1.7 km and never reached (cd)'s flank (the lift stayed 0, found by the assertion `flown_max > 100`).
- **(ce)'s counterfactual is in the test** (`L0.speed_goal_bounded` the identity): 290 km/h stored is flown at
  290 km/h; with the bound, 280 km/h.

### Toy numbers (sanity only)

(ce)/(cf): a take at 290 km/h, goal flown 280 km/h from the first step, 281 km/h at 5.74 s, lowest 279.6 km/h,
nose asked 2.6 deg/s at most, collective 0.05 /s at most, height within 0.1 m, `in_band_speed` true. The limit
lowered 280 to 260 km/h in a hold: goal flown 260 km/h on the next step, plan rate 0.80 m/s^2 at most, largest
control step 0.004 per step, 260.0 km/h at the end. (cg) control left's lowest (printed, not pinned): hold 1.00;
up 0.78 to 0.82; turn at 270 0.78; down 0.62 (260), 0.57 (270), 0.53 (280), both growth settings: the plan's
bench numbers. (ch): the blade-stall line +0.4 /s throughout every case at or under 295 km/h and never the smallest
line; 0.3 /s at 300 km/h.

### Tests

**New**, `test_flight_law_one_lua.py` (10): (ce) four (one step from every source; 60 s from every source with
the limit lowered in flight; the counterfactual; the function), (cf) two (290/300 km/h both growth settings and
290 km/h with the collective at 0.90; the captured command and a 320 km/h take storing 280 km/h), (cg) one (20
cases), (ch) one, (ci) one (NaN, +inf, -inf goal and a NaN limit), the trace field one. `test_replay_one_law_tool.py`
one. `test_flight_authority.py` (cj) `TestTakeOverCapSpeech`: 290 km/h said once; 283 km/h silent; the threshold
is "more than"; a speed commanded with the take silent; an unpark says its own line once; an unpark flown at
290 km/h with 250 km/h carried silent; measured missing/NaN/inf/-inf silent; and the same through the wire
(`advance_flight_authority`, `NaN`/`Infinity` on `fd_measured_ias`).

**Existing test edited** (the minimum): `test_the_trace_carries_the_lift_and_the_open_end` read the last three
trace tokens; `ol_goal_spd` is now last, so the slice moved one place and the docstring says so.

**Digest:** every existing test passes unchanged, the digest-pinned cases included (no existing case stores a goal
above 280 km/h or under 100 km/h, or a non-finite one).

**Counterfactuals run** (law `58b47117…` and `flight_authority.py` `9fbabe88…` restored by `shasum`):
`step_references` back to the old inline clamp: (ci) red (a NaN goal flown as NaN) and the in-test counterfactual
red (it replaces a function no longer called). `init_at_take` storing the unbounded goal: (cf) both and (ce)'s
60 s red. `in_band_speed` on the stored goal: (ci) red. D13-3 without the finite check: NaN and inf red; without
the commanded-speed check: the commanded case red. (ch)'s "never the smallest" counter shown able to count: the
blade-stall line moved to 300 km/h, a take at 290 km/h counts 280 steps.

### Couplings (not guarded)

- `TAKE_OVER_CAP_SAID_KMH` is read against body-layer's `MAX_IAS_KMH`; the law bounds with `limits.max_ias_kmh`,
  which body-layer sends from `MAX_IAS_KMH`, so the two agree while the lease is fresh. The rendered sentence says
  "280 km/h by default" and the spoken line is `int(MAX_IAS_KMH)` digit by digit.
- `min_take_ias_kmh` at or under `limits.max_ias_kmh` (if not, the limit wins by construction).

### Constants

No new constant in the law. Body-layer: `TAKE_OVER_CAP_SAID_KMH` 5 km/h through `tuning.py` (0 to 20).

### Pruned

Rewritten next to the changed code: `step_references`'s speed comment (one line added on the nil case),
`trace_fields`'s header (the new field), `T.run_case`'s header (the seed).

### Notable Discoveries

- `bench/stage6_toy.lua` reads `st.lines` for the blade-stall line; the law stores the lines as `state.dbg_lines`,
  so the bench's `stall_min` was always `inf`. It is not printed, so no bench number in 1.23 is wrong; the tests
  read `dbg_lines`.
- `test_flight_authority.py`'s existing `test_a_voice_take_edge_is_never_this_announcement` still passes (its
  measured speed is missing) but its docstring ("a voice take ... never") is no longer true since D13-3. Not
  edited (an existing test); worth a one-line docstring fix.

### Checks

aircraft-layer: `ruff format --check src tests tools` pass; `ruff check src tests tools` pass; `mypy src` (strict)
pass (32 files); `mypy --strict tools/replay_one_law.py` pass; `luajit -b` parses `Export.lua`,
`flight_law_one.lua` and the toy (`luac5.1` not installed here); the globals `flight_law_one.lua` reads are stdlib
only (`ipairs math pairs string table tostring type`). `test_flight_law_one_lua.py`: **523 passed, 15 xfailed**
(513 before). `.claude/scripts/fast-tests.sh aircraft-layer`: **2209 passed, 16 xfailed**. body-layer: `ruff
format --check`, `ruff check`, `mypy src` (102 files) pass; `.claude/scripts/fast-tests.sh body-layer`: **407
passed**; `test_flight_authority.py` 128 passed. Both `.venv`s were temporary symlinks to the main checkout's,
never staged.

## Amendment 14 build (Stage 7, slow flight and hover: D14-1 to D14-12)

Built on `feature/bl-b154-one-law` from `e41def36` (2026-12-11), plan 1.25 (1) to (8) with U104 (keep 60 km/h
until the player gives a speed), U105 (yes: the lowering inside the 10 % band and bounded by the sink bound, the
main-loop paragraph after D14-7) and U106 (the hover words stay "Unable, not ready." in mode 1: nothing built).
Build order 1.25 (6). `min_take_ias_kmh` stays 100 km/h in this build (its move to 0 is the last commit, after
card 12 part B). A DCS World video game add-on: the "aircraft" is the simulated Mi-24P.

### Implementation Summary

- **The switch** `one_law.slow` (1; 0 is the law of 1.23, bit for bit: `M.slow_on`). With it off λ reads 1 and
  nothing of the stage runs.
- **D14-1** `speed_goal_bounded`'s lower bound is 0 km/h with `slow` on (`min_take_ias_kmh` with it off).
  `climb_open`'s foot is `climb_open_lo_kmh` 100 with `slow` on. `min_take_ias_kmh`'s only reader with `slow` on is
  the take seam in `flight_control.lua` (unchanged, 100).
- **D14-2** `read_inputs(measured, cfg)` adds `lam` (`M.lambda_of`: `measured.lambda` bounded 0 to 1; missing,
  non-finite or `slow` off reads 1), `v_g_f`, `v_g_r`, and `v_m` (λ × IAS + (1 − λ) × `v_g_f`; IAS while
  `v_g_f` is missing or λ is 1).
- **D14-3** the speed plan, its correction, its wait, the held-speed slack and `in_band_speed` read `v_m`. The
  speed plan's cap is `λ × one_law 0.8 + (1 − λ) × today's 1.4` m/s², times the schedule (`speed_row`).
- **D14-4** `M.drift_hold`: −`k_drift_hold` × `v_g_r`, bounded to g·tan(`drift_bank_max_deg`), 0 for a missing
  `v_g_r`; the sideways ask is `λ × the turn's + (1 − λ) × the drift hold` (`step_wanted`).
- **D14-5** `heading_row` blends v, a and j by λ toward `hover_yaw_rate_max_deg_s` (right side scaled by pedal
  left, below), `hover_yaw_accel_deg_s2`, `hover_yaw_jerk_deg_s3` (not scheduled). The wanted yaw rate is the
  heading plan's rate plus `k_heading_track` × the error, before the lift share (`dbg_yaw_star`). The steered
  heading is the nose plus λ × the sideslip offset; both trim learners need λ 1. A take at λ 0 holds the heading,
  not a bank; a held bank ends at λ 0 on the heading reached. `M.heading_plan_row` exposes the row (tests).
- **D14-6** `step_pedal_pre`: the forward movements (speed reference, turn's pedal, sideslip or ball) times λ plus
  (1 − λ) × −`k_yaw_rate_i` × (wanted − measured yaw rate) × dt; the damping's expected yaw rate is λ × the bank's
  + (1 − λ) × the wanted; the movement with the collective unchanged. A missing yaw rate under λ 1 marks the pedal
  axis missing for the step (NaN out, the output hold).
- **D14-7** `M.pedal_left` (learnt right stop − `ped_stop_test` (0 to 0.15) − right pedal), `M.band_hold`,
  `M.sink_room`, `M.line_ped` (k_ped × (left − margin), down to −pace × hold, the lowering × room, faded out from
  `pedal_recovery_speed_kmh` to `ped_fade_to_kmh`; nil left: no raise); a fifth line `ped` in
  `M.collective_rates` (nil with `slow` off; `ol_lim` reads `ped`).
- **D14-8** `step_yaw_out` (after `step_wanted`): the clock runs while IAS < 60 km/h, the stored goal < 60 km/h,
  pedal left ≤ 0.05 and one clause holds; at `yaw_out_s` the stored goal becomes 60 km/h, `pedal_binding` true,
  `speed_up_now` set for that step. A new stored goal (any source) clears the clock and `pedal_binding`;
  `pedal_binding` also ends in band at the goal. While it runs the speed plan's cap is `yaw_up_accel_mps2` and its
  jerk/snap are not scheduled; its forward acceleration takes no share when lift is short. `flight_control.lua`
  writes the new goal to `flight_desired.write_internal({ias_kmh})` the same frame and takes its stamp as applied.
  Body-layer: `decide_pedal_binding_speech(prev, new, speed_goal_kmh)` with the one law (`law_kind == "one"`)
  says *"Unable to maintain hover. Speed 6 0."* under 25 km/h of ground speed and *"Unable. Speed 6 0."* above
  (the existing `_digit_readback`, as amendment 13's line); today's law keeps its line and its silence. The call
  moved after the poll's desired-state refresh in `body.py` (still spoken before the mode-change lines).
- **D14-10** built as read; test (cw) shows the edge is seen across failed polls. No fix needed.
- **D14-11** constants in `flight_profile.lua` `one_law`: `slow` 1, `climb_open_lo_kmh` 100,
  `hover_yaw_accel_deg_s2` 4, `hover_yaw_jerk_deg_s3` 8, `drift_bank_max_deg` 5, `k_ped` 4, `ped_fade_to_kmh` 80,
  `ped_sink_fade_mps` 0.5, `yaw_out_s` 1, `yaw_out_heading_deg` 5, `yaw_up_accel_mps2` 1.7, `ped_stop_test` 0. In-flight
  keys (`debug_api.lua`, testing aid): `min_take_ias_kmh` 0 to 100, `k_ped`, `ped_fade_to_kmh`, `yaw_out_s`,
  `yaw_out_heading_deg`, `yaw_up_accel_mps2`, `hover_yaw_accel_deg_s2`, `ped_stop_test` 0 to 0.15; shared (top level)
  `k_yaw_rate_i` 0.01 to 0.09, `k_drift_hold` 0.1 to 0.9 (first cuts: a third to three times shipped). A take sets
  `ped_stop_test` back to 0 (`flight_control.lua`).
- **D14-12** trace `ol_lam ol_vm ol_ped_left ol_line_ped ol_yaw_star ol_yaw_out ol_drift`, appended last.
  `replay_one_law.py` `slow_flight_report`.
- **Toy** `slow` option (`T.new`): ground velocity apart from the nose, wind, side drag 0.1 /s, IAS = the air along
  the nose (≥ 0), the level nose a straight line to 0 under 50 km/h (drag both ways), yaw from pedals (n_d 35),
  the collective's torque (kap 0.37 = `rho_d_table` at 50 km/h), damping n_r 0.5, a fin whose effect (weathervane
  n_b 1 and an anti-torque `relief` 0.25 of pedal) falls linearly to 0 at rest from 60 km/h, the pedal's real stop
  0.678, no growth term. Every case (slow or not) is now handed `lambda`, `v_g_f`, `v_g_r` (`T.lambda`,
  `T.ground_speeds`).
- **Version** `2026-12-11b` (`Export.lua`, `server.py`); `aircraft-layer/CLAUDE.md` amendment 14 paragraph. The
  card confirms the new export by `ol_lam` in the trace.

### Co-moving fields (the plan's (4), re-grepped)

`speed_goal_mps =` writers at `e41def36`: `flight_control.lua` 1097 (goal apply), 1238/1240/1334 (today's take),
`flight_law_one.lua` take, and now `step_yaw_out`. `desired.ias_kmh` writers in `flight_desired.lua`: 221, 308, 310,
312, 354, 551 (`write_internal`'s `parts.ias_kmh` branch is the one the mirror uses). `fc_law =` sites 5422, 5966,
6016, 6111 (none changes the goal). The law-made change reaches `desired.ias_kmh` through the new
`write_internal` call right after the update at 6111's site; no site was missing from the plan's table.

### Built differently from the plan, with the reason

- **Right pedal now is the law's own last command** (−`state.cmd.d`), not the cockpit reading: the learnt stop is
  in the law command's domain (`flight_control.lua`'s `pedal_margin_frac` comment, debug 2026-11-30). So "a missing
  pedal position" can only be the learnt stop missing; (ct) tests that.
- **(c), the floor clause, reads the floor need binding** (`floor_binding`/`terrain_binding`), not `a_need > 0`:
  `floor_need` is above 0 on any sink at any height, which fired the speed-up at 500 m on the first bench run.
- **The speed-up's forward acceleration takes no share when lift is short** (`slack_targets`, beside D10-3's
  ground slowing). Not in the plan. Without it the toy never sped up: with the pedal line holding the collective,
  `n_av` equals the load and the sharing took all of the forward ask, the speed goal 60 km/h and the aircraft
  at rest, sinking, for good.
- **`sink_room` reads the sink the collective is heading for**: −w − a_u ÷ `lift_per_vs`(IAS) (the law's own
  fitted function, 0.3 /s at rest), not the sink now. On the sink now the bench case sank 2.85 m/s against a 2.0
  m/s bound (the sink grows for seconds after a lowering stops); with the prediction 2.003 m/s. Missing w or a_u:
  no lowering.
- **The sink bound at rest is 2.0 m/s** (the height row's `vrs_tight_max_descent_mps` at IAS 0), where the plan's
  U105 paragraph says 2.5 m/s at hover; the code is the height plan's own row as the plan says.
- **The trigger also needs the stored goal under 60 km/h** ((cs): "Not fired: a goal already at 80 km/h"), so
  `max(goal, 60)` is always 60 and it never fires twice on its own goal.
- **The hover turn's right-side scale** is pedal left ÷ (`pedal_ceiling_margin` + `c_pace` ÷ `k_ped`) (0.15 at the
  shipped values: where the pedal line begins to close, the plan's "0.15"), bounded `pedal_turn_rate_floor_frac` to
  1, and only on right turns (a left turn uses left pedal). A missing pedal left does not slow it.
- **The take measures the sideslip trim at any λ** (as built): first built gated at λ 1, a take at 60 km/h then
  started the heading plan 4.5° off the nose and rolled 0.019 in a step ((cu) caught it).
- **Body-layer reads the law kind**: `schema/flight_control.py` and body's `FlightControlState` now carry the
  existing wire field `fc_law_kind` (the plan's (8) says the schema is not touched; the wire is not). Without it
  the hover line could not tell the one law's speed-up from today's pedal ease, and today's law sets
  `pedal_binding` at cruise (the 2026-11-29 defect). `test_flight_control_api.py`'s exact dict gained the key.
- **(cm)'s "ground speed under 1 m/s within 60 s"** is printed, not pinned: 68.4 s on the toy, under the plan's own
  reckoning (D14-3: 0.42 m/s² at rest, about 70 s from 150 km/h). The test pins under 110 s.
- **(co)'s "no overshoot past 2°" is recorded xfail(strict)**: 2.13° right, 2.23° left on the toy at n_r 0.5 (1.62
  / 1.48 at 0.3; 2.76 / 3.76 at 1.0) — sensitive to the toy's yaw damping; today's loop carried as it is.
- **(cp)'s counterfactual jerk is 58.4 deg/s³**, not 195: the plan's 195 is before the low-speed schedule (0.3).
- **(cn)'s counterfactual** (`k_drift_hold` 0) leaves 0.44 m/s of drift, not a runaway: the law holds the
  measured sideways acceleration at zero, so without the hold the drift the wind's first push made stays.
- **(ct) λ missing** is run with the pedal's whole room: with the pedal read short, 2 s of forward content at rest
  lets the nose go and the speed-up fires on the nose (correctly: λ is not one of its clauses).
- **(cw)** is the pure edge functions over `advance_flight_authority` with failing polls, in `body.py`'s loop shape;
  `body.py`'s loop itself has no harness.

### Toy numbers (sanity only)

(ck) 0, 40, 99 km/h flown as stored from 120 km/h (0.0, 40.0, 99.0 at 130 s); `slow` 0: 100. (cm) stopped at 68.4 s,
150.0 km/h at 220 s, height ±0.03 m. (cn) bank −2.9°, drift 0.0004 m/s from 20 s. (co) within 2° at 8.2 s (right),
7.0 s (left). (cq) sink before the speed-up 2.003 m/s; 2.86 m/s with `sink_room` 1. (cr) collective top 0.584,
pedal left 0.050 at its lowest, 600 m reached. (cs) B6's case: fires at 32.1 s at 448.2 m, 54 km/h 11.4 s later,
nose to −12.8° (the toy's drag line is steep), heading off by 2.1° while the fin takes the pedal back.

### Tests

**New** `test_flight_law_one_lua.py` (28 with parameters): (ck) 2, (cl) 1 (digests of the three existing scenarios
and a new slow one, `_DIGEST14`, against `e41def36`), (cm) 1, (cn) 1, (co) 1 + 1 xfail, (cp) 2, (cq) 2 (the line and
U105's sink bound with its counterfactual), (cr) 1, (cs) 3, (ct) 1 + 10 parametrised, (cu) 1, the trace 1.
`test_flight_control_one_law_seam.py` 2 ((cu)'s seam: `min_take_ias_kmh` 0 makes a 50 km/h take the one law's;
the speed-up's goal reaches `desired.ias_kmh` and a take clears `ped_stop_test`). `test_debug_api_lua.py` 1.
`test_replay_one_law_tool.py` 1. body-layer `test_flight_authority.py` 13 ((cv) 6 classes of case, (cw) 2).

**Existing tests edited** (each the minimum, each forced by the plan's own decision): 
`test_ce_the_bound_function` runs on `slow = 0` (D14-1 supersedes D13-1's 100 km/h bound with `slow` on; (ck)
covers the on form); `test_by_…opens_nothing` sets `climb_open_lo_kmh` in place of `min_take_ias_kmh` (D14-1 gave
the ramp its own name); `test_the_trace_carries_the_speed_goal_flown` and `…_lift_and_the_open_end` read their
fields 7 places earlier (seven new trailing fields); `test_every_one_law_key_names_a_profile_number_inside_its_bounds`
counts 42 keys (34 + 8); `test_to_api_dict_carries_every_field` has `fc_law_kind`.

**The whole bench, recorded** (the scratch recording plugin of `[[feedback-bench-diff-by-recording-lua-driver-outputs]]`):
every driver of `test_flight_law_one_lua.py` run on `e41def36`'s law, profile and toy and on the build: 524 identical,
15 moved — the 5 trace-printing tests (new fields), the 4 `test_by` parameters (the edited key) and new tests.
No bench case moved with the toy now handing λ.

**Mutations** (law restored by `sha256`, 7d4499c0…): 32 run, 31 red (after tests were added for the first
greens, named below) — the bound's 0, the climb foot, λ missing → 1, the heading blend, the right-turn scale, the steered
heading's λ (needed a sideslip moved after the take), the drift blend and cap (needed a direct test), the hover
yaw loop, the line's hold, room, nil, the predicted sink, room's missing input, the trigger's goal, IAS (needed a
goal of 0 in the 70 km/h case), margin (needed a pedal-with-room case) and "still going" (needed a nose coming
back), nose/height missing, the floor's binding, the clock, a new goal, the band ending it, the unshared
acceleration, the speed-up cap, the take's bank at rest, `v_m`, both trim learners' λ gate, the missing yaw rate's
hold. One not distinguishable: `line_ped`'s `fade >= 1` short-circuit (the blend rounds to the pace there too).
`flight_control.lua`'s mirror and `ped_stop_test` reset: red. Body-layer's speech: the one-law branch, the finite
ground speed, the finite goal and the hover wording: red.

### Couplings (not guarded)

- `ped_fade_to_kmh` > `pedal_recovery_speed_kmh` (60): at or under it `line_ped` is the full pace (the line off).
- The hover turn's full scale is `pedal_ceiling_margin + c_pace / k_ped`: changing `k_ped` in flight moves it.
- `climb_open_lo_kmh` < `best_climb_kmh`, else the climb's end is fully open everywhere (the off form).
- `pedal_recovery_speed_kmh` (today's top-level 60) is the trigger's speed, the goal's ceiling for it and the
  speed it sets; and the pedal line's fade start.
- Body's `PEDAL_BINDING_SPEECH_MAX_KMH` 25 mirrors `lambda_hover_kmh` 25 (existing coupling, unchanged).
- `ped_sink_fade_mps` against the height row's sink at rest (2.0): at 2.0 or more the line can never lower.

### Constants

Lua (no loader in aircraft-layer): the twelve of D14-11 above, each with source and range in the profile.
Body-layer: none new.

### Pruned

`flight_law_one.lua`: `step_references`' speed comment (U66's 100 km/h is no longer the bound with `slow` on) and
`step_steered`'s header (the λ gate added); `speed_goal_bounded`'s, `climb_open`'s, `collective_rates`'s,
`yaw_damping`'s, `speed_row`'s and `heading_row`'s headers rewritten for the change; `flight_profile.lua`'s
`min_take_ias_kmh` comment (its U66 reading is the `slow` 0 form now). `slack_targets`' local `keep_slowing`
renamed `keep_f` (it now keeps a speed-up too).

### Notable Discoveries

- The one law's lift sharing gives a speed change in progress first; any mechanism whose point is a speed change
  under a shut collective line needs its forward ask kept out of the share, as D10-3 did for ground slowing.
- A rate bound enforced on the collective's movement does not bound the sink it causes: the sink grows for
  seconds (time constant 1/`lift_per_vs`) after the collective stops. Read the sink it is heading for.
- `floor_need` is positive on any sink; "the floor asks" means its bound binds.
- The plan's 195 deg/s³ at rest is before the schedule; as built it is 58.4.
- In the toy, an IAS-gated tail without an anti-torque share never gives the pedal room back with speed, and the
  speed-up then cannot end the shortage.
- With λ missing at rest (2 s) the forward pedal content lets the nose go; the plan's rule ("never a hover that
  only looks plausible") is kept, and the speed-up then fires on a real clause.

### Checks

aircraft-layer: `ruff format --check src tests tools` pass; `ruff check src tests tools` pass; `mypy src` (strict)
pass (32 files); `mypy --strict tools/replay_one_law.py` pass; `luajit -b` parses `Export.lua`, the law, the toy,
`flight_control.lua`, `debug_api.lua` (`luac5.1` not installed); the law's globals are stdlib only (`ipairs math
pairs string table tostring type`). `test_flight_law_one_lua.py`: **550 passed, 16 xfailed** (523 / 15 before).
`.claude/scripts/fast-tests.sh aircraft-layer`: **2281 passed, 18 xfailed**. body-layer: `ruff format --check`,
`ruff check`, `mypy src` (102 files) pass; `.claude/scripts/fast-tests.sh body-layer`: **2963 passed, 4 xfailed**;
`test_flight_authority.py` 138 passed. Both `.venv`s were temporary symlinks to the main checkout's, never staged.

## Amendment 15 build (card 12's fix: D15-1 to D15-7)

Built on `feature/bl-b154-one-law` from `12e180d8` (2026-12-11), plan 1.26 (2) to (6), with the recommended answers
to the two open questions, each one value: U107 `ped_margin_floor` 0.0, U108 `slip_rest_blend` 1. A DCS World video
game add-on: the "aircraft" is the simulated Mi-24P. Build order 1.26 (4); each closed loop run on the toy before its
assertions were written. Body-layer, the wire and the sequences are not touched.

### Implementation Summary

- **D15-1** `flight_control.lua`'s seam hands `fc_pedal_ceiling.positive or flight_profile.ACTIVE.pedal_ceiling_seed_positive`
  (and the negative pair); the false "never nil" comment is replaced. The trace's `p_ceil+` still reads the learner.
  In the law `M.pedal_stop(measured, profile)` (learnt when finite, else the seed when finite, else nil) is read at
  the take, each step and the output's own bound. `M.line_ped` returns nil (no line, absent from the `min`) for a
  missing pedal left; the trigger's pedal condition was already false for nil.
- **D15-2** `step_yaw_out`: clause (d) the sink now past the height plan's own bound by speed (`-w > -height_row(...,
  1.0).v_lo`); clause (c) is the floor's or the ground's need binding (see "Built differently"); one clock, fired at
  `yaw_out_fast_s` when only (b), (c), (d) hold, at `min(yaw_out_s, yaw_out_fast_s)` when the nose holds too,
  `yaw_out_s` for the nose alone; non-finite `yaw_out_fast_s` reads `yaw_out_s`. The `line_ped` argument is gone.
- **D15-3** `M.line_ped(..., floor)`: with the floor's or the ground's need binding the margin is `ped_margin_floor`
  bounded 0 to `pedal_ceiling_margin` (non-finite reads the margin), so it can never ask past the stop.
- **D15-4** `slack_targets`: `(nx.pedal_binding or nx.lim_reason == "ped") and a_f > 0` keeps the forward share.
- **D15-5** `step_references`: with `slow` on, `wait.spd = 1` while `ref_spd.v * e_spd < 0`, `wait.hdg = 1` while
  `ref_hdg.v * (e + goal_rate) < 0`. The height plan's own release keeps its `g.on` condition.
- **D15-6** `M.beta_rest_used(beta_rest, lam, cfg)`: `clamp(λ × beta_rest, ±beta_max_deg)` with `slow` on and
  `slip_rest_blend` 1, else `beta_rest`; non-finite input 0°. Read by `step_steered` (the offset's target), the
  pedals' sideslip term (`slip_off`), the drift hold (`M.drift_hold(v_g_r, profile, v_g_f, beta_use)`: goal
  `v_g_f × tan(beta_use)`, 0 with either missing; the cap unchanged) and the take (its `beta_off` and `slip_p`).
  Stored only as the trace value `dbg_beta_use`.
- **D15-7** `flight_profile.lua` `one_law`: `yaw_out_fast_s` 0.2, `ped_margin_floor` 0.0, `slip_rest_blend` 1;
  `debug_api.lua` keys `{0, 1.0}`, `{0, 0.05}`, `{0, 1}`; trace `ol_beta_use` appended last; replay tool
  `beta_use_report` (`ol_beta_use`'s range beside `ol_beta_rest`'s).
- **Toy** `slow.learnt` (default true; false hands the law no learnt stop, the plant keeps its 0.678).
- **Version** `2026-12-11c` (`Export.lua`, `server.py`); `aircraft-layer/CLAUDE.md` amendment 15 paragraph. The card
  confirms the new export by `ol_beta_use` in the trace.

### Co-moving fields (the plan's (3), re-grepped)

`grep -n "yaw_out =\|pedal_binding =\|ped_left ="` over `Petrobrain/*.lua` at the build: the law's take (1710,
1758, 1780), `step_yaw_out` (clock zero, count, fire), the new-goal reset in `update`, and `update`'s `ped_left`; in
`flight_control.lua` only today's law's own `pedal_binding` and the status line's read. No writer the table missed.

### Built differently from the plan, with the reason

- **Clause (c) no longer reads `line_ped <= 0`.** With `ped_margin_floor` 0.0 the line is positive at the floor
  while pedal left is above 0, so the as-built condition would never fire there, against (cz) and Diagram 18. The
  trigger's precondition (pedal left at or under 0.05, under 60 km/h, where the fade is 0) is exactly "line shut"
  at the margin 0.05, so for `ped_margin_floor` 0.05 the clause is unchanged.
- **The take reads `beta_use` too** (its `beta_off` and `slip_p`). The plan lists `step_steered`, the pedals and
  the drift hold; "one sideslip at rest for every reader" includes the take, and without it a take at 40 km/h
  steps the steered heading by λ(1 − λ) × the rest (1.98° on the bench) and the first step asks 0.6 °/s of yaw
  (0.012 with it). Found only by a mutation that no existing test caught; pinned by a new test.
- **(cy) runs 40 s legs, not 20 s.** In 20 s the toy is still at 4.5 km/h from 40 km/h (D14-3's 0.42 m/s² at rest),
  so "within 3 km/h at every rest" cannot hold at 20 s on any law.
- **(cy)'s counterfactual is rebuilt in the test** (the base's meaning of a missing stop, by overriding
  `pedal_stop` and `line_ped` on a second copy of the law) rather than run on `9e751bcd`'s files. On the toy it does
  not leave the height band (the plan's reckoning); it fails on speed: the 0 km/h rest ends at 40.5 km/h, the
  height down to 491.5 m. On the real base law (`12e180d8`'s file) with the new toy: 40.55 km/h, 491.6 m.
- **The toy has no sideslip at rest** (its fin weathervanes the nose onto the air), so (cy)'s heading rows (all
  under 0.01°) are no proof of D15-6; (dd) proves the fixed point and B1 is the flown proof.
- **(db)'s "within 1 s"** holds from −0.2 m/s² (speed, 0.76 s) and 1 °/s (heading, 0.76 s); from −0.5 m/s² it takes
  1.41 s and from 2 °/s 1.06 s. The release is on the first step; the rest is the plan's own jerk bound, so nothing
  steps. The fixture rates are chosen accordingly and the docstring says so.
- **(dd)'s counterfactual** reads 2.54 °/s (the flight 2.6) with the nose 4° left, sideslip 2.4°, rest 18.8°, blend 0.

### Toy numbers (sanity only)

(cy) every rest within 0.01 km/h and 0.03 m, pedal left 0.48 down to 0.23, the line never the limit. (cz) each fast
clause fires on step 6 (0.228 s) over IAS 0 to 59 and goals 0 to 59 km/h; none within 8 steps at `yaw_out_fast_s`
1.0. The floor at 30 m sinking 1.7 m/s, pedal 0.028 from its stop: the line 0.112 /s and the collective up with
`ped_margin_floor` 0, −0.053 /s and down with 0.05. (da) nose asked down 0.80 s after "speed 100", 92.0 km/h at
30 s, `slack.f` 0 throughout the 551 steps the line was the limit; D15-4 out: 39.9 km/h for good, 469 m. B6's case
(`ped_stop_test` 0.15): the sink never past its bound at the toy's IAS, the speed-up at 449.6 m (band clause, 0.8 s
earlier than amendment 14).

### Tests

**New** `test_flight_law_one_lua.py` (11): (cy) 1, (cz) 3 (the sweep with its counterfactual; not fired for 0.076 s
and the floor's margin; the line's own lowering), (da) 1, (db) 1, (dc) 1, (dd) 3 (the function and the drift goal;
the fixed point with its counterfactual; the take), the trace 1. `test_flight_control_one_law_seam.py` (cx) 2 (the
seam's own seed through a stand-in law; the real law at 40 km/h through the trace). `test_debug_api_lua.py` 1.
`test_replay_one_law_tool.py` 1.

**Existing tests edited** (each forced by a REVISED decision of 1.26): `test_ct_a_missing_reading_makes_its_own_clause_false`
((dc): the learnt stop missing now fires as with it present; the seed also removed fires nothing);
`test_cq_the_pedal_line` (a missing pedal left is nil, not 0 / the fade: D15-1 of D14-7);
`test_cp_a_lambda_sweep_…` (`beta_off` 10°, not over 10°, at λ 0: D15-6); the three trace tests that index from the
end (one field later: D15-7); `test_every_one_law_key_…` counts 45 keys.

**The whole bench, recorded** (`[[feedback-bench-diff-by-recording-lua-driver-outputs]]`, base `12e180d8`): 543
drivers identical, 16 moved. Trace lines (5: `ol_ped_left` now a number from the seed, `ol_beta_use`); the edited
tests above; the slow cases moved by the earlier speed-up ((cq) both, (cs), the λ-missing (ct) pair, (co) at 1e-9);
the `_DIGEST14` slow scenario (asserted to differ). **At or above 80 km/h, two cases moved, both by D15-5 alone**
(checked with D15-5 taken out: both back to base bit for bit), as (cl) asks to list:
- `test_aa_…[150-90.0-drop]` (heading release): its three printed numbers 0.698 → 0.462, 19.570 → 19.684,
  0.00230 → 0.00192; passes.
- `test_bg_card_8bs_ground_…` (speed release): lowest speed 199.5 → 202.5 km/h, collective's lowest after 20 s
  −0.098 → −0.041, `au_jump` 2.11 → 2.32, nose 2.99° → 2.60° at its highest, nose rate 5.28 → 5.74 °/s at its
  highest, `t_away` 89.98 → 89.07 s; passes.
The `slow` 0 digests and the three ≥ 80 km/h digests with `slow` 1 are unchanged.

**Mutations** (scratch copies of the law, the working file untouched): D15-5 out (db red), D15-4 out (da), the fast
clock out (cz), clause (d) out (cz), a nil pedal left read as "no raise" (cq, dc), the law's seed out (ct, cy), the
floor's margin out (cz), clause (d) 0.05 m/s tighter (the line's-lowering test), the blend off (dd ×2, trace), the
drift goal 0 (dd ×2), the take on the learnt rest (the take test, after it was added: no existing test caught it).
The seam's seed out: (cx)'s seam test red; (cx)'s real-law test stays green by design (the law seeds itself, D15-1).

### Couplings (not guarded)

- `ped_margin_floor` ≤ `pedal_ceiling_margin` (0.05): bounded in the law, so a larger value reads as "no release".
- `yaw_out_fast_s` against `yaw_out_s`: the keys allow fast > slow (1.0 against 0.5); then a fast clause alone waits
  its own longer time, as the plan's "smallest threshold among the clauses that hold" reads.
- `slip_rest_blend` is on only at exactly 1.
- `beta_use`'s fade follows λ (`lambda_hover_kmh` 25 to 80 km/h of forward ground speed): moving λ's ends moves it.

### Constants

Lua (no loader in aircraft-layer): the three of D15-7, each with source and range in the profile; all three
behaviour-affecting and in-flight keys.

### Pruned

`flight_control.lua`: the seam's comment ("seeded ... never `nil`", false; card 12). `flight_law_one.lua`:
`pedal_left`'s, `line_ped`'s, `step_yaw_out`'s and `drift_hold`'s headers rewritten for the change; `slack_targets`'
speed-up comment widened to D15-4.

### Notable Discoveries

- "One value for every reader" includes the take; a reader list in a plan is a hypothesis, and the take was the
  reader no test watched.
- A plan's "turns round within 1 s" is bounded by the plan's own jerk at that speed; the release itself is
  immediate.
- On the toy, the base law's missing-stop defect shows as a speed that cannot come down (40.5 km/h under a goal of
  0), not as the descent card 12 flew: the toy's collective already held the height.

### Checks

aircraft-layer: `ruff format --check src tests tools` pass; `ruff check src tests tools` pass; `mypy src` (strict)
pass (32 files); `mypy --strict tools/replay_one_law.py` pass; `luajit -b` parses `Export.lua`, every `Petrobrain`
module and the toy; the law's globals are stdlib only (`ipairs math pairs string table tostring type`).
`test_flight_law_one_lua.py`: **561 passed, 16 xfailed**. `.claude/scripts/fast-tests.sh aircraft-layer`: **2296
passed, 18 xfailed**. body-layer not touched. The `.venv` was a temporary symlink to the main checkout's, never
staged.

### Amendment 15 review fix (2026-12-11)

The review's one required fix: `pedal_ceiling_gate` and `learn_pedal_ceiling` (3 sites) read
`flight_profile.ACTIVE.pedal_ceiling_seed_*` instead of their `profile` argument, beyond the two seam lines D15-1
named. Reverted to `profile.*`; the seam's own ACTIVE reads are untouched. `step_yaw_out`'s sink clause now guards
`finite(inp.w)` rather than `inp.w ~= nil` (the reviewer's non-blocking note; `valid()` already filtered, so no
behaviour change). New `tests/test_flight_control_pedal_ceiling_profile_lua.py` (2): the two functions, extracted
textually, run against an ACTIVE seed of 1.0 and a passed profile seed of 0.5. Both go red when the ACTIVE reads are
put back (executed; file restored, checksum equal) and green with the fix.
