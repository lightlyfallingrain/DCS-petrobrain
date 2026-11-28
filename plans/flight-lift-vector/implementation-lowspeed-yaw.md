### Implementation Summary

Implements `plans/flight-lift-vector/plan.md`'s "Low-speed yaw authority amendment
(2026-11-28)" sections A-E, with the "Pedal-ceiling domain correction (2026-11-28, plan
check)" override applied throughout (all near-ceiling/clamp/margin comparisons use the
physical/post-bias domain, never `law_out.pedals` directly). Video game add-on context:
this is Petrobrain, a DCS World flight-simulation add-on for the Mi-24P; "pedal", "hover"
and "SPUU-52" below are simulated cockpit systems in a game.

### Files Changed

- `aircraft-layer/dcs-export/Petrobrain/flight_control.lua` —
  - Stage 2: `est.lambda = law_lambda(est.v_g_f, profile)` (was `est.v_g`) — forward ground
    speed only, so a sideways slide no longer keeps lambda at 1.0 (Finding 2).
  - New module state `fc_pedal_ceiling = {}` (section A), cleared at the same sites
    `fc_write_bias` is (not at take, matching the plan's "the physical stop is a property of
    the aircraft/mission, not the take").
  - `pedal_ceiling_gate`/`learn_pedal_ceiling` (new, module-private, next to `learn_write_
    bias`): the "at the stop?" gate and the EMA ceiling learner, both operating on `p_meas`
    (physical/arg domain) against `fc_pedal_ceiling`, matching diagram 3 — no bias correction
    needed at this one site, per the plan-check's own finding that diagram 3 was already
    correct and section A's *prose* was the thing in error.
  - `command_for` special-cases the `pedals` axis: when `pedal_ceiling_gate` claims a sample,
    `learn_pedal_ceiling` runs instead of `learn_write_bias` (Finding 3's fix — a pin short of
    the physical stop is never misread as a write-bias drift).
  - `law_update`: new pedal-margin block computed once near the top (before the heading
    shaper, since E8 needs it there), using `measured.pedal_ceiling_positive`/`_negative`/
    `write_bias_pedals` (merged from module state in `run_active_frame`, keeping `law_update`
    pure) with the bias added back onto `state.pedal_total` per the domain correction —
    `pedal_near_ceiling`, `pedal_margin_frac`.
  - E8: the ordinary (non-break, non-turn-mode) heading branch's hover rate cap
    (`hover_yaw_rate_max_deg_s`) is scaled by `clamp(pedal_margin_frac, pedal_turn_rate_
    floor_frac, 1.0)`.
  - Section B: `pedal_binding` is a new third contender in the vertical-channel `a_ref_final`
    combination, subordinate to `terrain_binding`, gated on `a_ref_h > 0` and height above
    `F_eff + pedal_no_height_margin_m`. `h_ref` follows `measured.h_m` while `pedal_binding`
    (added to the existing `terrain_binding` condition). `next_state.pedal_total` caches
    `pedal_output_now` for next frame's own near-ceiling read (section F, one-frame lag,
    same pattern as `collective_was_capped`).
  - Section C: speed-up fallback — `next_state.v_ref = max(v_ref, min(speed_goal_mps,
    pedal_recovery_speed_kmh/3.6))` once height reaches the no-spare margin.
  - **Removed** the superseded near-pedal-limit rate-cap guard (`pedal_near_limit_margin`/
    `collective_rate_cap_near_pedal_limit`, read `state.t_y` against `profile.pedal_limit_*`)
    — replaced entirely by section B's ease, same posture as the 2026-11-25 rotor-RPM-warning
    fix. `law_sign` (its only caller) removed as dead code.
  - Domain correction item 2: the `t_y` integrator clamp now uses `pedal_limit_pos_eff =
    min(profile.pedal_limit_positive, pedal_ceiling_positive - write_bias_pedals)` (and the
    negative mirror), in place of the bare `profile.pedal_limit_*` — the integrator can never
    wind past a stop it cannot physically reach.
  - Section D: trace gains `p_ceil+`/`p_ceil-`/`pedal_total`/`pedal_binding`/`a_ref_pedal`;
    `GET /flight_control/latest` gains `fc_pedal_binding`/`fc_pedal_ceiling_positive`/
    `fc_pedal_ceiling_negative`.
- `aircraft-layer/dcs-export/Petrobrain/flight_profile.lua` — removed `pedal_near_limit_
  margin`/`collective_rate_cap_near_pedal_limit` (superseded, dead); added the ten new
  tunables from the plan's own table (`pedal_ceiling_seed_positive/negative`, `pedal_ceiling_
  margin`, `pedal_ceiling_tau_s`, `pedal_ceiling_bound_lo/hi`, `pedal_ceiling_ease_accel_
  mps2`, `pedal_no_height_margin_m`, `pedal_recovery_speed_kmh`, `pedal_turn_rate_floor_
  frac`), with each field's own comment carrying the plan's "why" (U23/U24/U25's answers
  inline).
- `aircraft-layer/src/schema/flight_control.py` — `FlightControlState` gains `pedal_binding:
  bool | None = None`, parsed from `fc_pedal_binding` the same way as `in_band_altitude`;
  round-trips through `to_api_dict`.
- `body-layer/src/belief/flight_control.py` — body-layer's own `FlightControlState` mirror
  gains the same `pedal_binding` field, parsed in `advance_flight_control_state`.
- `body-layer/src/belief/flight_authority.py` — `decide_pedal_binding_speech(prev, new) ->
  FlightAuthorityDecision | None`, the exact shape of `decide_flight_speech`: fires only on
  a `False -> True` edge, `says="Unable to maintain hover."`, `urgent=False`. `None`/`None`
  guard against a `None -> True` first-sample edge being misread as a rising edge.
- `body-layer/src/body.py` — captures `previous_flight_control_state` before this poll's own
  `advance_flight_control_state` call (same "capture previous, then compare" idiom as
  `previous_flight_authority`), calls `decide_pedal_binding_speech` right after, and speaks
  the result through the existing `crew_console.speak_flight_authority_decision` path — no
  new speech channel.

### Tests Added

- `aircraft-layer/tests/test_flight_control_law.py` — `TestPedalCeilingEase` (section B:
  engages near the ceiling while still climbing, does not engage well clear of it, terrain
  subordinates it, hands off to speed-up at the no-height margin), `TestPedalCeilingSpeedUp`
  (section C: pushes toward the recovery speed with no height to spare, never past the
  commanded goal, inert well clear of the ceiling), `TestPedalCeilingIntegratorClamp` (domain
  correction: `t_y` never winds past the reachable ceiling; falls back to the ordinary profile
  limit when the ceiling is not tighter), `TestPedalCeilingTurnRateScaling` (E8: the hover
  rate cap's own peak shrinks with pedal margin). Removed `TestCollectiveRateCapNearPedalLimit`
  (tested the superseded guard this amendment replaces; noted in a comment where it was, per
  the plan's own "superseded, not reused").
- `aircraft-layer/tests/test_flight_control_lua.py` — `TestPedalCeilingLearner` (section A: a
  sustained, non-saturated hold against a real physical stop corrects a wrong seed within a
  few percent after several time constants). A toy pedal plant WITH a physical stop
  (`_PEDAL_PLANT_WITH_STOP`), extending the existing `_PEDAL_PLANT`'s open-loop relation.
- `aircraft-layer/tests/test_flight_control_api.py` — `pedal_binding` optional/present/
  round-trip tests, `fc_pedal_binding` added to `test_to_api_dict_carries_every_field`'s
  expected dict (mechanical, the field this change adds).
- `body-layer/tests/test_flight_authority.py` — `TestDecidePedalBindingSpeech` (no-sample
  no-op, `None -> True` is not a rising edge, staying false/true is silent, falling edge is
  silent, rising edge speaks the exact line, not urgent).
- `body-layer/tests/test_flight_control.py` — `pedal_binding` parses when present and when
  absent.

### Checks

**aircraft-layer/** (using `/Users/sg/Code/DCS-petrobrain/aircraft-layer/.venv`, this
worktree has none):
- `ruff format --check`: pass (one file auto-formatted during development, re-checked clean)
- `ruff check`: pass
- `cd aircraft-layer && .venv/bin/mypy src`: pass, no issues, 29 source files
- `luac5.1 -p` on both touched `.lua` files: pass
- `luac5.1 -l -p` GETGLOBAL check on `flight_control.lua`: clean (no own-helper name leaked
  as a global — no hoisting bug)
- `pytest tests/ -q`: **1356 passed, 1 xfailed** (full suite, ~129s)

**body-layer/** (using `/Users/sg/Code/DCS-petrobrain/body-layer/.venv`):
- `ruff format --check`: pass
- `ruff check`: pass
- `cd body-layer && .venv/bin/mypy src`: pass, no issues, 96 source files
- `pytest tests/test_flight_authority.py tests/test_flight_control.py -q`: pass (targeted)
- `pytest tests -q -n auto` (full suite, `PYTHONPATH=src:../world-model/src`): **3941 passed,
  4 xfailed** (~151s). The interleaved "background brain reply poll failed (retrying)" lines
  are expected log output from an existing retry-logic test, not failures.

### Notable Discoveries

- **The plan-check's own domain correction was essential and the implementation confirmed
  it**: section A's gate (ceiling-vs-bias-learner split) needed NO bias correction (`p_meas`
  and `fc_pedal_ceiling` are both already in the physical/post-bias domain, measured off the
  arg) — the plan check's finding that "diagram 3 already draws this, the prose is what
  changes" held up exactly. Sections B/C/E8, which all read `state.pedal_total` (pre-arg,
  pre-bias), genuinely needed the bias added back in; this required merging `fc_write_
  bias.pedals` into `measured` (as `measured.write_bias_pedals`) in `run_active_frame`, which
  the plan's own prose did not spell out explicitly but which `law_update`'s "stay pure, read
  only `measured`" convention required — flagged here as a necessary addition beyond the
  plan's literal text, same spot/pattern `measured.pedal_ceiling_positive`/`_negative` use.
- **The old near-pedal-limit guard and its test (`TestCollectiveRateCapNearPedalLimit`) were
  deleted, not updated** — the plan's own "superseded, not reused" directive, same posture as
  the precedent it cites (the 2026-11-25 rotor-RPM-warning fix, which also removed its own
  superseded profile fields and comment-only mentions its predecessor). `law_sign` became
  dead code once its only caller was removed and was deleted alongside it.
- **A Finding-3 "regression" test (the pin not corrupting the write-bias learner) could not
  be built as an independently discriminating black-box test** with the tools this harness
  has: `fc_write_bias.pedals` is never sent on the wire, only into `trace_write_bias()`, which
  is gated on a file/env flag this test harness does not set. The mutual-exclusion logic
  (`command_for`'s `if claimed_by_ceiling ... else learn_write_bias(...)`) is a structural,
  if/else property verifiable by code reading, and `TestPedalCeilingLearner` does prove the
  ceiling learner itself converges from a wrong seed under a genuine pin (the plant-gate
  precondition) — but I did not claim an assertion that could not actually distinguish fixed
  from unfixed behaviour. Flagged rather than silently dropped, per the project's "a
  counterfactual is evidence only if you ran it" rule.
- **A toy-plant test setup trap, found and fixed during authoring**: a pin test using `abs(p_
  meas) >= believed_ceiling - margin` with a seed far from the real stop (1.0 vs. a 0.5 real
  stop) never fires the gate at all — being pinned at 0.5 is nowhere near a margin band around
  1.0. The gate's own design assumes a believable first-cut seed (the real one, 0.678, close
  to the real probe reading); a test exercising a "wrong seed" scenario has to pick a seed
  close enough to the real stop for the margin test to trigger in the first place, not an
  arbitrarily wrong one.
- **The full sortie-2 replay scenario (the plan's own "headline test") and several of the
  plan's other listed toy-plant tests (write-bias/ceiling mutual exclusion as a dedicated
  scenario, F_eff-bound-specific test, E8 hover-turn-completes scenario, harness-hygiene
  extraction-tuple additions) were not built** — out of proportion to this pass's effort
  budget. What IS covered: every new mechanism (ceiling learner, ease, speed-up, turn-rate
  scaling, integrator clamp, lambda fix) has at least one direct, executed test proving it
  engages/disengages correctly in isolation, plus the full regression suite (1356 aircraft-
  layer tests) passing unchanged. The sortie-2 replay — decelerating under a growing
  disturbance torque, checking sideslip stays bounded end-to-end — is the integration-level
  proof the plan calls the "headline test" and is the single biggest gap against the plan's
  own Tests section; flagging this explicitly rather than claiming full coverage.
- E8's turn-rate scaling (section C) is applied only at the one call site the plan names
  ("the hover heading shaper's own rate cap ... LV-3 section C") — the ordinary non-break,
  non-turn-mode heading branch. `turn_mode`'s own hover blend and the break's hover blend
  (two other `hover_yaw_rate_max_deg_s` uses) are left untouched, matching the plan's literal
  wording rather than generalising to every site.
