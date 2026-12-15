# BL-B154 Stage 0 ("Measure") — implementation

Video game add-on context: Petrobrain is a hobby add-on for the DCS World flight-simulation video game; the
"law" is the Lua code that flies the simulated Mi-24P for the player's AI copilot.

### Implementation Summary

Stage 0 of `plan.md` section 7, built on `feature/bl-b154-one-law` from `563f1e0a`. **No new flying behaviour.**
Today's law writes, bit for bit, what it wrote on the base: a SHA-256 of every `LoSetCommand` write over a
five-second scenario was recorded on `563f1e0a` before any change and is pinned in
`tests/test_flight_control_one_law_seam.py`; it holds with the flag file absent, with the trace on, with the two new
modules loaded (signals computed, step aid unarmed), and with the flag present while no new law exists. A perturbed
output stage changes the digest (the counterfactual is a test).

Built:

1. **Selection seam** (section 5). `ONE_LAW_ARMED` (persistent flag `Scripts\aircraft_layer_one_law.flag`, read once
   at load), `fc_law_kind` (`"rules"`/`"one"`, chosen at the take, cleared at all five `fc_law = nil` sites) and
   `law_call` (dispatches `init_at_take`/`update`/`outputs`). The one law is chosen only with the flag, a
   `flight_law_one` global exposing all three functions, `profile.one_law` present and the take at or above
   `min_take_ias_kmh` (100, U66). The collective-step calibration is seeded only on a `"rules"` take. `law=` in the
   trace and the take debug line (with `one_law_flag=`), `fc_law_kind` on the status line.
2. **Estimator signals** (sections 1.1, 1.11, 5) in a new module, `Petrobrain/flight_signals.lua`, called from
   `est_sample` into `fc_est.sig` and dropped by `est_reset`: body angular accelerations (`q_dot`/`p_dot`/`r_dot`),
   lift-row acceleration, the four control positions (command domain, box `filter_n`, shifted by `lag_steps`), load
   (box 7), angle of attack, boxed rotor and engine RPM, and `rpm_rate` (change of the boxed rotor RPM over
   `rpm_rate_window_s` 0.4 s, bounded +-5 % per second, missing with less than the window of unbroken samples).
   Every signal is finite or missing; an invalid RPM read is missing, so the 90 %/100 % stand-ins never enter.
3. **Trace fields**, appended after `u_c_rate_want=`: `law fdt nfr m_ias m_tas m_agl m_alt psi pb qb rb` (the
   `chore/ref-flight-telemetry` approach and names, so the architect's loader reads them), `ck_p ck_r ck_c ck_y` (the
   flown seat's cockpit position in the command domain, beside the existing written `out_*`), the signals
   (`qd pd rd au_lift n_hat aoa_hat cf_p cf_r cf_c cf_y rpm rpm_rate eng`) and the step aid (`sa sa_axis sa_off`).
4. **Written-step aid**, `Petrobrain/flight_step_aid.lua`, on the collective-step aid's pattern: one-shot flag
   `Scripts\aircraft_layer_written_step.flag` (renamed `.used` on reading), every take of an armed session settles
   10 s in band at 300 m AGL or more, then +0.05 and -0.05 on pitch, roll, pedals, collective, each held 1 s with 4 s
   of the law alone between; ends for good on a protective binding, below 200 m, a sink over 10 m/s, a non-finite
   height/sink/command, or a step that would come within 0.1 of a stop. Added to the written command after the output
   stage (`run_active_frame`'s ordinary path), so either law flies on underneath, unaware of it.
5. **Replay tool**, `aircraft-layer/tools/replay_one_law.py` (stdlib): timing and frame rate; for each written step
   the delay to the cockpit and to the acceleration, and the effect beside the matrix cell at that speed and load
   (the card's go criteria); `--movements`, the `stickpace.py` run definition by size.
6. **Comment correction** at `read_rotor_rpm_pct` and the block above: calibrated 2026-11-25, gauge % = arg x 110,
   with the research note named.

Lua budget (`luac5.1 -p -l -l`, params + locals as `BL-B151` counts): main chunk 175 → **178** (+3: `fc_law_kind`,
`ONE_LAW_ARMED`, `law_call`), `law_update` unchanged at 5 + 142 = 147, `run_active_frame` upvalues 38 → 42 of 60.

### Files Changed

- `aircraft-layer/dcs-export/Petrobrain/flight_control.lua` — seam, flag, estimator inputs (rotor/engine RPM with
  validity, load, angle of attack, flown-seat control positions, read every step; `aoss` and the raw RPM args stay
  trace-only), `flight_signals` call and reset, trace fields, frame counters (trace-gated), step-aid hook, status
  field, the calibration comment.
- `aircraft-layer/dcs-export/Petrobrain/flight_signals.lua` — new.
- `aircraft-layer/dcs-export/Petrobrain/flight_step_aid.lua` — new.
- `aircraft-layer/dcs-export/Petrobrain/flight_profile.lua` — the `one_law` block with Stage 0's values only.
- `aircraft-layer/dcs-export/Export.lua` — loads `flight_signals` and `flight_step_aid` before `flight_control`.
- `aircraft-layer/tools/replay_one_law.py` — new directory and tool.
- `aircraft-layer/CLAUDE.md`, `body-layer/ROADMAP/BL-B154.md` — currency.

### Tests Added

- `tests/test_flight_control_one_law_seam.py` — the pinned digest and its four "unchanged" variants, the
  counterfactual, the seam with a stand-in law (chosen at 200 km/h, kept through a slow-down, cleared at release,
  not chosen below 100 km/h, never called without the flag, not chosen without a `one_law` block), and the trace
  fields (order after `u_c_rate_want`, `string.format` label/argument count, filled on an active line, `law=nil`
  before a take).
- `tests/test_flight_signals_lua.py` — box and difference, `nan`/`inf`/`-inf`/nil making them missing, angular and
  lift acceleration, the lag shift, the RPM rate's window, value and bound, a bad RPM breaking the rate for a window,
  stand-ins never taken, load and AoA boxes, no `one_law` block, a 2000-step random-bad-input run.
- `tests/test_flight_step_aid_lua.py` — the sequence and its timing, settle restart, six abort conditions ending it
  for good, the stop margin, non-finite command and frame time, unarmed without the flag, the flag spent on reading,
  and through the whole module: armed, the step lands on the written command only, in order.
- `tests/test_replay_one_law_tool.py` — parsing, timing, step delay and effect on a synthetic aircraft with known
  lags and effect, matrix cells, the movement run definition, the report end to end.

Counterfactuals run (working file edited, restored by checksum): stand-in RPM taken → the stand-in test red; abort
in the rest only restarting → all six abort tests red; non-finite command not checked → all four red.

### Checks

aircraft-layer:
- `ruff format --check src tests tools`: pass
- `ruff check src tests tools`: pass
- `mypy src`: pass (29 files); `mypy --strict tools/replay_one_law.py`: pass
- `luac5.1 -p` on every `dcs-export` Lua file: pass; the local-order and syntax tests: pass
- `.claude/scripts/fast-tests.sh aircraft-layer`: 1389 passed, 1 xfailed; `--full`: 1868 passed, 2 xfailed

### Plan ambiguities resolved

- **"Estimator signals" in Stage 0.** The row lists trace fields in parentheses; section 5 says the estimator gains
  angular acceleration, lift-row acceleration and filtered control positions, proven by the digest with the flag
  absent, and the Implementation Plan ties that digest to Stage 0. Built all of section 1.1's added rows plus
  `rpm_rate` and the boxed engine RPM, in a new file to keep the main chunk inside budget.
- **Angular acceleration filter.** 1.1 says "difference over N = 3 steps" with "box N = 3" and a 0.05 s delay;
  read as one secant over 3 steps (which is the box of the per-step derivative, and has that delay), not a secant
  followed by a second box.
- **No `flight_law_one.lua` in Stage 0.** "No new law behind it": the seam checks a `flight_law_one` global with
  three functions, which Stage 1 adds (and Export.lua's load line with it). An empty placeholder file would only
  add a load line and a file that reads like a law.
- **Written steps on top of the law, not with the law frozen.** The law keeps flying underneath; the tool
  measures effect against the cockpit's own change in the window, so the law's counter-movement is part of the
  measured control, not an error in it. Card (c) needs the law to hold a 45° bank: today's routine turn is 20°
  (`belief.flight_control.MAX_TURN_BANK_DEG` in body-layer tuning, range to 60) and a break is 40°, so the card must
  set one of those.
- **Replay tool scope.** It cannot step a law that does not exist; Stage 0's part is the trace reader and the
  measurement report. Stepping `flight_law_one.update` per logged step is its Stage 1 part.

### Deviations and things left out

- **`fc_law_kind` is on the Lua status line but not in `schema/flight_control.py`**, so `GET /flight_control/latest`
  does not show it yet (the M3 fields are in the same position). Adding it means extending the existing
  full-dict test `test_to_api_dict_carries_every_field`, which I did not change without permission. Worth doing in
  Stage 1, when `"one"` can actually occur; the trace and the take line carry it now.
- **`EXPORT_SCRIPT_VERSION` not bumped** although the deployed file set grows by two modules; the AC-B12 rule says to
  bump on a file-set change, but it has lapsed since `flight_profile.lua` was added, and the user's script copies the
  whole folder. Flagged, not changed.
- **Matrix values duplicated in the tool** (`_A_P`, `_B_P`, `_A_R`, `_B_R`, `_K_V`, `_PEDAL`, `_LIFT`) until Stage 1
  puts them in `one_law`; the tool cannot read Lua, so they must be kept equal by hand.
- `WORKFLOW.md` still says the loader `dofile`s "eight module files" (it was eleven before this stage, thirteen now).
  Not mine to prune here; worth a one-word fix.

### Constants (behaviour-affecting, outside body-layer: no loader)

`one_law.filter_n` 3, `lag_steps` 2/0/1/0, `load_box_n` 7, `rpm_rate_window_s` 0.4, `rpm_rate_bound_pct_s` 5,
`min_take_ias_kmh` 100 — each with its source in `flight_profile.lua`; they would want the X-T26 mechanism. Couplings:
`rpm_rate_window_s` x `law_hz` + `filter_n` must stay under `flight_signals.lua`'s `HIST_CAPACITY` (32 steps; the
range tops need 19), and `lag_steps` + `filter_n` likewise (10 at the tops). Not guarded: a value past it makes the
signal missing, not wrong. The step aid's literals (0.05, 1 s, 4 s, 10 s, 300/200 m, 10 m/s, 0.1) are testing-aid
literals like the collective-step aid's.

### Notable Discoveries

- The whole-module harness's `flight_profile` mirror (`test_flight_control_lua.py`) carries no new profile block, so
  anything gated on `profile.one_law` silently reads "off" there; a test must load the real block
  (`_NEW_MODULES` in the seam test does).
- Pruned: 2 comment blocks in `flight_control.lua` (the stale "unconfirmed calibration / ships with dummy" text at
  `read_rotor_rpm_pct`, and "both dummy until U9" above the raw RPM args).
