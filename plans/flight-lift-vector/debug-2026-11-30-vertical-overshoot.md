### Debug Report

Video game add-on context: Petrobrain is a hobby add-on for the DCS World flight-simulation
video game; "collective", "pedal", "yaw" and "sortie" below are simulated Mi-24P systems in a
game, nothing here touches real hardware.

Branch: `feature/bl16-lift-vector-law` @ `ca5f848f` (worked on `debug-vertical-overshoot`, this
worktree's own branch checked out directly at that tip -- the worktree's prior base, `main`'s
`7b7919df`, shared no recent ancestry with the feature tip, so a `git merge --ff-only` was not
possible; `git checkout -B` onto `ca5f848f` instead, confirmed by `git rev-parse HEAD`).

### Observed Issue

`docs/acceptance/2026-11-30-sortie-feedback.md`, Sortie 8 (user, verbatim): *"Climb and descend -
FAIL. collective response is very very slow leading to significant overshoot and oscillating
correction."* The previous vertical debugger (`debug-2026-11-30-vertical.md`) fixed only the
80 km/h descent-creep defect and deferred this one, speculating it "implicates the pedal domain"
(the parallel debugger's scope on this file, per that report's own text). The main loop doubted
that read, since the overshoot happens at ~150 km/h -- nowhere near the pedal ceiling -- and
asked for verification from the trace rather than assumption.

Trace: `s8-aircraft_layer_flight_trace.log` (sim t = 0-270 s), three commands at ~150 km/h
(t=21.6, 84.5, 127.6): `h_ref` runs 128 -> 265 -> 186 -> 216 m over a ~60 s swing, `w_ref` to
±11-12 m/s, `u_c_rate` only ~0.05-0.1/s.

### Hypothesis

**Not the pedal domain, and not a genuinely slow collective gain.** The vertical channel's own
reference shaper, `w_ref`, has no braking-distance ceiling of its own -- unlike its exact sibling
in the speed channel, `dv_ref`, which got one on 2026-11-25 (`debug-2026-11-25.md`, "fifth
re-fly") for precisely this failure mode: *"without this ceiling, `a_ref_v` saturating at
`speed_accel_cap` for several seconds lets `dv_ref` wind up past what the critically-damped
feedback... can brake back to zero in time, producing exactly the overshoot/hunting."*

`w_ref` plays exactly the role `dv_ref` plays for `v_ref`: a reference RATE, produced by a
critically-damped acceleration law (`a_ref_h = omega_alt^2*err_h - 2*zeta*omega_alt*w_ref`) whose
only bound is the comfort cap (`alt_accel_cap`, 1.0 m/s^2 at full schedule). On a large altitude
step, `a_ref_h` saturates at `+alt_accel_cap` for long enough that `w_ref` climbs well past the
speed that braking at that same cap could still arrest before `h_ref` reaches the goal -- the
reference overshoots on its own, with no plant, no collective, and no pedal domain involved at
all. The "very very slow... oscillating correction" the user reports is the perceived symptom of
this: the collective is chasing a reference that itself swings tens of metres past the goal and
back, which reads as slow/oscillating even though the collective's own rate (`k_collective`) was
never separately shown to be insufficient.

### Evidence

1. **The listed `h_ref`-snap-to-measured condition never fires at 150 km/h.** Every branch that
   can snap `h_ref` (`terrain_binding`, `floor_binding`, `pedal_binding`, `terrain_routine_
   binding`, `pedal_capped_low_speed and climb_commanded`) requires either real terrain data
   (not applicable mid-cruise over flat ground), proximity to the floor (the sortie's altitudes,
   80-265 m AGL, stay well clear of `floor_agl_m`), or `ias_kmh < pedal_recovery_speed_kmh` (60);
   the sortie holds ~150 km/h throughout these three commands. So the overshoot is not a snap
   artifact -- it has to be the ordinary shaper's own output.
2. **Toy-plant reproduction, open loop (no plant/collective at all):** drove `law_apply_goal`
   (128 -> 265 m AGL, matching the sortie's own first climb) through `law_update` with `measured.
   h_m`/`w_mps` fed straight from `state.h_ref`/`w_ref` each step -- isolating the reference
   shaper from every other mechanism. Pre-fix: `h_ref` overshoots to 299.0 m (34 m past the 265 m
   goal, ~25%) before a single sign-change settle back to exactly 265.0 m. This reproduces the
   defect's *kind* exactly (a large, damped-but-real overshoot on a plain climb command) with
   nothing but the shaper; the sortie's own larger swing (128 -> 265 -> 186 -> 216, repeating)
   layers the real aircraft's own collective lag and three separate commands on top of this same
   mechanism, which this isolated reproduction does not need to explain.
3. `w_ref` peaking near 12 m/s against a 1.0 m/s^2 braking cap implies a kinematic stopping
   distance of ~72 m (`v^2/2a`) -- in the right range to explain the measured ~80 m of visible
   overshoot (265 -> trough ~80, well past a plain return to 128).

### Fix Applied

`aircraft-layer/dcs-export/Petrobrain/flight_control.lua`, `law_update`, immediately after
`next_state.w_ref = state.w_ref + a_ref_final * dt`: mirrors the speed channel's `dv_ref_ceiling`
exactly --

```lua
if a_ref_is_plain_shaper then
    local w_ref_ceiling = math.sqrt(2.0 * math.max(alt_accel_cap, 1e-6) * math.abs(err_h))
    next_state.w_ref = law_clamp(next_state.w_ref, -w_ref_ceiling, w_ref_ceiling)
end
```

`a_ref_is_plain_shaper` was already computed a few lines above (the climb-pedal-scale guard) and
is `true` exactly when none of `floor_binding`/`terrain_binding`/`terrain_routine_binding`/
`pedal_binding` is active -- scoping the new ceiling to the ROUTINE case only, same posture as the
goal-jerk ramp's own protective bypass (U27) a few lines earlier. A genuine protective demand
(ground/floor/pedal-ceiling) must reach its own uncapped, sane-value target without this routine
bound in its way; those branches already carry their own sane-value clamps (`protective_w_cap_
mps`, the VRS cap, the power governor) further down, untouched by this change. This is root
`CLAUDE.md`'s "Sane values, always" ranking applied directly: aircraft limits/controllability
(this fix) ranks with the routine profile here, strictly below the protective branches, which the
scoping preserves exactly.

No new tunable was introduced -- the ceiling is derived from the existing `alt_accel_cap` and
`err_h`, the same two quantities `a_ref_h` itself already reads, just as `dv_ref_ceiling` derives
from `speed_accel_cap`/`err_v` rather than adding a new constant.

**Collective rate (`k_collective`) was not changed.** Question 3's premise (whether the gain
itself is too slow) turned out not to be the root cause: once the reference stops winding up,
the collective is no longer being asked to chase an exaggerated, reversing demand, which is what
read as "very very slow... oscillating" to the user. No measurement in this pass showed `k_
collective` itself to be insufficient against a *correctly* shaped reference, so per "a need must
be real before it is acted on," no change was made there.

### Test fixture correction (pre-existing test, not a new regression)

`TestM3EaseDownCapDirect` (`tests/test_flight_control_law.py`) injects `state.w_ref = -50.0`
directly with the take's own altitude goal set exactly at the measured height (`err_h == 0`), to
isolate the (different, pre-existing) ease-down `max()` cap from the shaper. That combination --
a large `w_ref` with zero altitude error -- is exactly what the new ceiling now forbids (`w_ref_
ceiling` collapses to ~0 when `err_h` is 0), so both of that class's tests landed at `w_ref ~= 0`
instead of their intended `-10.0`/`-49.95`-ish values; one assertion (`w_ref >= -10.0`) happened
to still pass by coincidence, the other (`w_ref < -40.0`) did not. Corrected the fixture's
`h_m`/`asl_m` from 150.0 to 2000.0 (keeping the baro goal at 150.0), so `err_h` is a genuine
-1850.0 m -- comfortably past the ~61 m stopping distance the injected -50.0 m/s itself needs --
leaving the new ceiling inert and the ease-down mechanism isolated exactly as the class's own
docstring intends. This is a fixture correction for a combination the corrected law can no longer
reach, not a weakening of either mechanism's own test coverage.

### Verification

- New regression tests (`TestVerticalReferenceBrakingDistanceCeiling`, 2 cases, climb and
  descent) -- confirmed RED against the pre-fix module (`git stash` of the production change,
  re-run, restored afterward): `max_h=299.013` (climb) and `min_h=93.987` (descent) both fail
  their `< goal ± 5.0` bounds. GREEN after the fix: `max_h`/`min_h` both within 0.1 m of goal.
- `TestM3EaseDownCapDirect` (2 cases, fixture corrected as above) -- both pass post-fix.
- Full `aircraft-layer/tests/test_flight_control_law.py`: 206 passed, no other regressions.
- Full `aircraft-layer/tests`: 1406 passed.
- `ruff format --check src tests` / `ruff check src tests`: clean (one file reformatted by `ruff
  format` after the test edit, then re-checked clean).
- `cd aircraft-layer && .venv/bin/mypy src`: clean (`Success: no issues found in 29 source
  files`).
- `luac5.5 -p` on every `dcs-export/*.lua`: clean except the two pre-existing `Export.probe-*.lua`
  `const`-variable failures, unrelated and present before this change (confirmed in
  `debug-2026-11-30-s7.md` too); `flight_control.lua` itself loads clean under `luajit`.
- Does not address: the pedal-domain forward-flight yaw gap (`debug-2026-11-30-s7.md`'s own
  "not fixed -- stopping at diagnosis" defect 2) and the break-turn pitch wobble -- both out of
  this pass's scope per the task brief.
