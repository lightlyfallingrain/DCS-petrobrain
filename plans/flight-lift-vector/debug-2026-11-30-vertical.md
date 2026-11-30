### Debug Report

### Observed Issue

`docs/acceptance/2026-11-30-sortie-feedback.md`, Sortie 8 (branch
`feature/bl16-lift-vector-law` @ `78d9c0cc`; this fix built against the later
`e5f23abe`), two complaints:

1. Climbs/descents at ~150 km/h overshoot by tens of metres and swing back over ~60 s
   (`h_ref` 128 → 265 → 186 → 216 m, `w_ref` to ±11 m/s).
2. Descent at 80–85 km/h (t=235–270, goal 300 → 200 m AGL): `w_ref` sits around −2 m/s and
   decays toward 0 in proportion to the remaining height (≈ `err / 46 s`) — "much too slow, it
   takes forever to reach desired alt." 85 km/h IAS is above `vrs_ias_threshold_kmh` (50), so
   the VRS cap (Decision 31) is confirmed not the cause, as the user suspected.

This report covers defect 2 (the descent creep) only, per scope — the pedal domain and the
150 km/h overshoot both implicate mechanisms owned by the parallel debugger working the
pedal-ceiling/slow-yaw-in-deceleration defects in these same files, and are not touched here.

### Hypothesis

`law_apply_goal` (`aircraft-layer/dcs-export/Petrobrain/flight_control.lua`, the `goal.alt_m`
block) set `next_state.climb_commanded = true` **unconditionally on every altitude command**,
including a descent, on the stated assumption "a lower/unchanged goal never produces a positive
`a_ref_h`, so the flag is simply inert for those commands." That assumption is false: the
critically-damped altitude shaper's own braking term (`a_ref_h = omega^2*err_h - 2*zeta*omega
*w_ref`) goes positive *while descending*, exactly to arrest the sink before the (lower) goal
arrives — ordinary behaviour, not a defect on its own.

`climb_commanded` gates one `h_ref`-follow-measured branch further down in `law_update`:

```
if terrain_binding or floor_binding or pedal_binding or terrain_routine_binding
    or (pedal_capped_low_speed and state.climb_commanded)
then
    next_state.h_ref = measured.h_m
else
    next_state.h_ref = state.h_ref + next_state.w_ref * dt
end
```

With `climb_commanded` wrongly left `true` for the whole of a commanded descent, every frame
where the braking phase (a_ref_h > 0, ordinary) coincided with `pedal_capped_low_speed` (own
cause — near pedal ceiling at low IAS, which this sortie's large sideslip/yaw issue produced
repeatedly) snapped `h_ref` straight to `measured.h_m`. That erases the shaper's own position
error (`alt_goal_agl - h_ref`) each time it fires, leaving only whatever lag the real,
collective-slowed aircraft already has between itself and the goal — which decays on its own,
slower, time constant as the real aircraft (not the reference) approaches the floor the slow
collective can sustain. That is exactly the "first-order creep ≈ err/46 s" the user measured.

### Evidence

- Trace (`s8-aircraft_layer_flight_trace.log`, t≈238.039→238.077, one frame, dt≈0.038 s): `h_ref`
  jumps from 295.45 to 297.33 (+1.9 m) in a single frame while `w_ref` is essentially unchanged
  (−2.145 → −2.151) — impossible via the ordinary `h_ref += w_ref*dt` integration (would move
  `h_ref` by ≈ −0.08 m, not +1.9 m). `pedal_binding`/`terrain_return`/`floor_binding` are all
  logged `false` at both frames, ruling out every *other* branch that can trigger the
  follow-measured snap — leaving `pedal_capped_low_speed and state.climb_commanded` (not logged,
  but the only remaining path) as the trigger. `lambda=0.882`, `aoss=32.7°` (large sideslip,
  consistent with the sortie's separately-reported slow-yaw-in-deceleration issue) is consistent
  with `pedal_near_ceiling` being true at that moment.
- `rotor_rpm_pct` (`rot42 * 110.0`) computed at ≈96%, well clear of `rotor_rpm_warning_pct` (88)
  — ruled out as an alternative explanation for the anomalous frame.
- `vrs_ias_threshold_kmh = 50.0` (`flight_control.lua` LIMITS) vs. measured IAS ≈73–85 km/h over
  the descent — confirms the user's own read that VRS does not apply here.
- Regression tests added to `aircraft-layer/tests/test_flight_control_law.py`
  (`TestClimbCommandedTracksGoalDirection`), run against the pre-fix code by temporarily
  stashing the Lua change: `test_an_agl_descent_command_leaves_climb_commanded_false` and
  `test_descent_command_does_not_snap_h_ref_to_measured_mid_descent` both failed exactly as
  predicted (`climb_commanded` read `"true"` for a descent; `h_ref` snapped from 450 to exactly
  500, the measured height, instead of staying near 450). Both pass after the fix; the
  climb-direction and baro-goal tests were green both before and after (unaffected scenarios).

### Fix Applied

`law_apply_goal`'s `goal.alt_m` block now derives `climb_commanded` from the goal's own
direction instead of setting it unconditionally:

```lua
local effective_alt_ref = goal.alt_ref or state.alt_goal_ref or "agl"
if effective_alt_ref == "agl" then
    next_state.climb_commanded = goal.alt_m > state.h_ref
else
    next_state.climb_commanded = true
end
```

`state.h_ref` stands in for "the current height" the same way `break_entry_h_m = state.h_ref`
already does a few lines above — `law_apply_goal` has no `measured` argument. `h_ref` is always
AGL-denominated (M3 section C), so the comparison is exact for an AGL goal, which is the only
frame this project currently commands in. A barometric goal's own AGL equivalent cannot be
derived here (no ASL-AGL offset available without `measured`), so that case is left at the old,
always-`true` behaviour — a narrower, already-existing posture (inert-unless-also-near-pedal-
ceiling), not the measured defect, and not exercised by any current sortie or test.

This is a vertical-channel/`h_ref` fix only — no pedal-domain field (`pedal_margin_frac`, the
ceiling tests, the integrator clamp) was touched, and no bound was loosened or tightened; the
mechanism's own gating condition was simply wrong about which commands it applies to.

### Verification

- New tests (`TestClimbCommandedTracksGoalDirection`, 4 cases) — RED before the fix (2 of 4,
  the ones exercising a descent), GREEN after, confirmed by stashing/restoring the Lua change
  and re-running.
- Full `aircraft-layer/tests/test_flight_control_law.py`: 203 passed, no regressions.
- `luac5.5 -p` on `flight_control.lua`: syntax OK (the two pre-existing `Export.probe-*.lua`
  syntax failures are unrelated `const`-variable issues on untouched files, present before this
  change).
- `ruff format --check` / `ruff check` on the touched test file: clean.
- Does not address: the 150 km/h overshoot (defect 1) or the pedal-domain/slow-yaw mechanisms
  that triggered `pedal_capped_low_speed` so often in this sortie — both are the parallel
  debugger's scope on this same file.
