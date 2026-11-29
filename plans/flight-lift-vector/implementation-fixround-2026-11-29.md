### Implementation Summary

Fix round 2026-11-29, addressing `plans/flight-lift-vector/review-2026-11-29.md`'s two required
fixes, `alignment.md`'s "Plan check — 2026-11-29 — fix batch amendment" findings 3 (stale plan
text) and the yaw-test note, plus two mid-task change requests from the coordinator (answers to
the two questions the original "Do NOT change" guard had left pending): restore the speed-up
trigger's "no height to spare" condition, and extend `blind_write` to the SAU hand-back
channel-on presses.

Video game add-on context: Petrobrain is a hobby add-on for the DCS World flight-simulation video
game; "collective", "pedal", "floor", "terrain" and "SAU" below are simulated Mi-24P systems in a
game, nothing here touches real hardware.

### Files Changed

- `body-layer/src/belief/flight_control.py` — added `FlightControlState.measured_ground_speed`
  (km/h, mirrored from the wire's `fc_est_v_g`, m/s) via a new, finite-checked parse helper
  (`_as_optional_ground_speed_kmh`); wired into `advance_flight_control_state`. Updated the
  dataclass's own module-map docstring line.
- `body-layer/src/belief/flight_authority.py` — `PEDAL_BINDING_SPEECH_MAX_KMH` 80.0 → 25.0 (user
  direction, mid-review); comment rewritten to cite the hover boundary (`lambda_hover_kmh`,
  `BL-B144`'s own spec text) rather than the forward-law boundary it used to mirror.
  `decide_pedal_binding_speech` now gates on `new.measured_ground_speed`, not `new.measured_speed`
  (IAS) — the hover boundary is a ground-speed quantity, and at a 25 km/h threshold the old
  IAS/ground-speed divergence under wind is a real correctness gap, not a rounding error.
- `body-layer/config/defaults.toml` — regenerated (`tools/generate_defaults.py --write`); rendered
  line read directly, confirms the new default (25.0) and the rewritten first sentence.
- `body-layer/tests/test_flight_authority.py` — `TestDecidePedalBindingSpeech` updated to
  `measured_ground_speed=`; added a test proving the fix (`test_a_rising_edge_with_high_ias_but_
  low_ground_speed_still_speaks`: high IAS, low ground speed, still speaks — a regression back to
  `measured_speed` would make it go silent).
- `body-layer/tests/test_flight_control.py` — `server_with_sample` fixture gains `fc_est_v_g`;
  asserts the km/h conversion. New `TestAdvanceFlightControlStateGroundSpeedFinite`: `nan`/`inf`/
  `-inf` on `fc_est_v_g` all degrade to `None` (root `CLAUDE.md`'s standing finite-float rule,
  since this is a new wire-boundary float).
- `aircraft-layer/dcs-export/Petrobrain/flight_control.lua` — added a diagnostic-only field,
  `next_state.dbg_terrain_routine_binding`, mirroring `terrain_routine_binding`'s own local (see
  "Notable Discoveries" below for why this was needed).
- `aircraft-layer/tests/test_flight_control_law.py` — new `TestU21RevisedGroundOnlyTerrainGate`:
  the regression-test gap review required fix 2 named (defect 1, the actual root cause of both
  2026-11-29 sorties, had no test anywhere in this file).
- `body-layer/ROADMAP/BL-B145.md` (new), `body-layer/ROADMAP/body-layer-backlog.md` — minted
  `BL-B145` for the yaw-coupled regression open item (debug pass's own open question 2, which
  `alignment.md`'s "Whole-plan check findings — closed?" flagged as a dropped, untracked
  deferral).
- `plans/flight-lift-vector/debug-2026-11-29.md`, `plans/flight-lift-vector/plan.md` — referenced
  `[[BL-B145]]` at the open item; marked three passages in "Floor protection — needed means
  needed" (the pseudocode block, the Mermaid diagram, and the "Tuning constants (revision)"
  paragraph) `Superseded 2026-11-29`, per alignment.md finding 3.

**Mid-task change request 1 — restore the speed-up trigger's "no height to spare" condition**
(coordinator relayed the user's answer, "(a)": keep the 2026-11-28 order):

- `aircraft-layer/dcs-export/Petrobrain/flight_control.lua` — section C's speed-up `if` no longer
  includes `pedal_capped_low_speed`; it is now exactly the height-margin condition
  (`pedal_near_ceiling and a_ref_h > 0.0 and measured.h_m <= f_eff + pedal_no_height_margin_m`),
  the pre-widening trigger. `pedal_capped_low_speed` itself is unchanged and still gates the
  `h_ref`-follow/wind-up guard; the graded climb suppression stays keyed on the broader `pedal_
  low_speed_regime` (never depended on height). Comments at both sites rewritten.
- `aircraft-layer/tests/test_flight_control_law.py` — two new tests in `TestPedalCeilingSpeedUp`
  (see "Tests Added"). Every pre-existing test in that class already passed unmodified under the
  restored condition — their fixtures all happen to be height-short scenarios (confirmed by
  reading each one, not assumed).
- `plans/flight-lift-vector/plan.md`, `plans/flight-lift-vector/debug-2026-11-29.md` — superseding
  notes at the speed-up section, the Mermaid diagram's own `PB`/`SPEEDUP` edge (now matches the
  diagram again, so no further correction needed there), and a new "Decisions Requiring User
  Input" entry recording the answer.

**Mid-task change request 2 — SAU hand-back channel-on `blind_write`** (coordinator relayed the
user's answer, "yes," scoped to H/K/T on, `p_spuu_power` explicitly excluded):

- `body-layer/config/sequences/mi-24p/effectors.toml` — `blind_write = true` added to
  `p_sau_h_channel_on`, `p_sau_k_channel_on`, `p_sau_t_channel_on`. `p_spuu_power` (the
  adjustable-stops toggle, `absolute_write` shape) and `p_sau_b_channel_on` (the altitude channel,
  deliberately left off at hand-back, so `controls-to-player.md` never presses it) are untouched.
- `body-layer/tests/test_body.py` — `test_shipped_sau_channel_on_registry_entries_carry_blind_
  write` (the real shipped registry, both fixes' channels) and `test_hand_back_presses_sau_on_
  through_a_readback_timeout` (a shipped-shape sequence/registry, H/K/T real device/cmd/arg
  values from `config/effectors-raw/mi-24p.toml`, driven through the real poll loop with `read_
  args` failing throughout — confirms all three still write).
- `plans/flight-lift-vector/plan.md`, `plans/flight-lift-vector/debug-2026-11-29.md` — the open
  item marked resolved, new bullets in the Tests list and "Decisions Requiring User Input."

### Tests Added

- `TestDecidePedalBindingSpeech::test_a_rising_edge_with_high_ias_but_low_ground_speed_still_speaks`
  — the IAS/ground-speed fix itself: 140 km/h IAS, 20 km/h ground speed, must still speak.
- `TestAdvanceFlightControlStateGroundSpeedFinite::test_non_finite_ground_speed_degrades_to_none`
  (parametrized `nan`/`inf`/`-inf`) — the new boundary float's finite-check.
- `TestU21RevisedGroundOnlyTerrainGate` (4 tests) — defect 1's regression lock:
  - `test_flat_terrain_with_an_altitude_goal_step_produces_no_terrain_demand` — sortie 2's shape
    (a climb-goal step over flat terrain): `terrain_binding` stays `false`, no demand.
  - `test_flat_terrain_with_a_developed_sink_produces_no_terrain_demand` — sortie 1's shape (a
    break's own sink over flat terrain): same.
  - `test_a_genuine_upslope_fires_the_routine_branch_capped_never_the_protective_one` — U21's own
    purpose still works: a distant, shallow slope fires only the routine branch
    (`dbg_terrain_routine_binding`), capped at `alt_accel_cap_mps2`, never `terrain_binding`.
  - `test_a_real_ridge_the_routine_climb_cannot_clear_engages_protection_within_the_sane_caps` —
    closed-loop toy plant (same technique as `TestM3TerrainClimbScenario`): a steeper/closer ramp
    the capped-only routine branch cannot clear in time engages `terrain_binding`, bounded by
    `protective_w_cap_mps` (confirmed never exceeded) and never crosses the floor.

Every parameter in these four tests was found by running the actual Lua law against candidate
scenarios first (a scratch probe, not committed), not guessed — see "Notable Discoveries."

- `TestPedalCeilingSpeedUp::test_capped_with_height_to_spare_eases_and_does_not_speed_up` — capped,
  slow, 200 m AGL (floor 40): eases (`pedal_binding` true), `v_ref` stays near 0.
- `TestPedalCeilingSpeedUp::test_capped_with_no_height_to_spare_speeds_up_with_no_collective_rise`
  — capped, slow, 42 m AGL: speeds up to the recovery speed, `w_ref` stays at exactly 0 until
  then; isolated from `floor_binding`/`terrain_binding` to exercise the height-margin trigger
  alone. Both parameter sets found by running the law directly before committing (same probe
  technique as the defect-1 tests above).
- `test_shipped_sau_channel_on_registry_entries_carry_blind_write` — the real shipped registry:
  H/K/T-on `True`, `p_spuu_power`/`p_sau_b_channel_on` `False`; H/K/T-off and B-off still `True`
  (unaffected by this change).
- `test_hand_back_presses_sau_on_through_a_readback_timeout` — a `blind_write`-carrying sequence
  built from the real device/cmd/arg values, driven through the real poll loop with every readback
  failing for the whole run: all three presses still land.

### Checks

**aircraft-layer/**
- `ruff format --check`: pass (90 files already formatted)
- `ruff check`: pass
- `mypy src`: pass, no issues, 29 source files
- `luac5.1 -p` on `flight_control.lua`: pass; `GETGLOBAL` check: clean (every global read is a
  genuine DCS API, Lua stdlib, or an established cross-module helper; none of the new/renamed
  locals leaked)
- `pytest tests -q` (full suite, final run): **1387 passed** (was 1381 at the start of this round;
  +4 `TestU21RevisedGroundOnlyTerrainGate`, +2 `TestPedalCeilingSpeedUp`)

**body-layer/**
- `ruff format --check`: pass (236 files already formatted)
- `ruff check`: pass
- `mypy src`: pass, no issues, 96 source files
- `pytest tests -q` (full suite, `PYTHONPATH=src:../world-model/src`, final run, parallel via
  `pytest-xdist`): **3954 passed, 4 xfailed** (was 3948 passed/4 xfailed at the start of this
  round; +6 net from the new tests across `test_flight_control.py`/`test_flight_authority.py`/
  `test_body.py` — the `background brain reply poll failed (retrying)` lines are an unrelated,
  pre-existing async-worker log line in a background-thread test, not a failure)
- `test_tuning_defaults_toml.py`: pass (the regenerated `defaults.toml` is not stale)

### Notable Discoveries

- **`terrain_routine_binding` was never observable from outside `law_update`** — it is a plain
  Lua local, never written to `next_state`/`state`, unlike `terrain_binding`/`floor_binding`
  (confirmed by `grep`). Review required fix 2(b)'s own wording ("asserting `terrain_routine_
  binding` fires") could not be satisfied without a diagnostic field, so one was added
  (`next_state.dbg_terrain_routine_binding`, same posture as `dbg_terrain_w_floor`/`dbg_a_ref_
  pedal` — never read by any `law_*` function, diagnostic/test-observability only). Flagging
  explicitly since this is a source change beyond the two named required fixes' literal text,
  though it is the same kind of addition `dbg_a_ref_pedal` already is, not a behaviour change.
- **The protective and routine terrain branches share the identical gate shape** (`t >
  ground_asl`, where `t` is the look-ahead point's bare-ground ASL height) — they differ only in
  `c`/`baseline_asl` (the protective branch anchors to `f_eff`, the floor; the routine branch
  anchors to the commanded AGL goal, which can be much higher). This was not obvious from reading
  the code alone — confirmed by running small Lua probes against four candidate scenarios before
  committing to the closed-loop test's ramp parameters (ramp start/slope/length), rather than
  guessing values and iterating in the committed test file.
- **The toy plant's "power governor" lead clamp (`w_ref_lead_max_mps`) can move `w_ref` by more
  than `protective_accel_cap_mps2 * dt` in a single frame** — a direct `min`/`max` assignment, not
  an accel-integrated step, so a naive per-frame-delta assertion in the new closed-loop test would
  have been too strict and either flaky or wrong. The committed test instead asserts the governing
  invariants directly: `terrain_binding` fires, `|w_ref|` never exceeds `protective_w_cap_mps`
  while bound, and the floor is never crossed — not a per-frame delta bound.
- **`body-layer`'s own `_as_optional_float` in `flight_control.py` (used by every other field on
  this dataclass) is not finite-checked**, unlike the sibling helper of the same name in
  `flight_authority.py`. The new `measured_ground_speed` field uses its own finite-checked helper
  (`_as_optional_ground_speed_kmh`) rather than the existing unguarded one, per root `CLAUDE.md`'s
  standing rule for a boundary float. The pre-existing gap on the other fields is out of scope for
  this fix round — flagging per the standing instruction to note, not silently fix, scope
  expansions.
- Neither worktree here carries its own `.venv` — all checks ran against the main checkout's
  venvs (`/Users/sg/Code/DCS-petrobrain/{aircraft-layer,body-layer}/.venv`), per this session's own
  dispatch note.
- **A synthetic `SequenceFile` built for a firing test needs its own `step_delay_s` set
  explicitly, or every row after the first silently waits a whole poll.** The new SAU hand-back
  test's first version advanced only the H-channel write per poll — `SequenceFile.step_delay_s`
  defaults `None`, which falls back to `EFFECTOR_SEQUENCE_STEP_DELAY_S` (nonzero), not to the real
  shipped `controls-to-player.md`'s own `step-delay-s = 0` header. Found by running the test and
  reading `belief/effector_engine.py`'s own `advance` loop, not assumed from the fixture's shape.
- **`terrain_routine_binding`/protective gate both reduce to `t > ground_asl`** (above) means the
  real distinguishing case between "routine fires alone" and "protective also engages" is the
  look-ahead point's own magnitude relative to each branch's different `c`/`baseline_asl`, not the
  gate itself — a scenario with *any* rising ground ahead will pass both gates' conditions; only
  the magnitude comparison (`a_ref_terrain_capped > a_ref_final`) decides whether the protective
  branch's own capped value actually exceeds the current demand. Both new closed-loop/direct
  tests were tuned against this, not against the gate alone.
