### Implementation Summary

BL-16 floor protection — "needed means needed" (video game add-on: Petrobrain, DCS World
Mi-24P — simulated flight systems, nothing here touches real hardware). Implements
`plans/flight-lift-vector/plan.md`'s "LV-2 rework — established-sink floor fix" (the mechanism's
own derivation) as amended by "Floor protection — needed means needed" (no profile-constant
emergency cap; break/general/pedal-ease-exit reconciled through one `floor_binding`; terrain's
own capped demand replaced by the uncapped one once genuinely binding; U27 = YES — every
protective demand bypasses the `goal_jerk_*` ramp; U28 = no return state).

### Files Changed
- `aircraft-layer/dcs-export/Petrobrain/flight_control.lua` — new `floor_binding` mechanism in
  `law_update`'s vertical channel: the established-sink stopping-margin trigger, placed before
  the terrain/pedal combination block; terrain's own demand changed from "trigger capped, apply
  capped" to "trigger capped, apply uncapped once binding"; `pedal_binding`'s candidate gate
  gains `and not floor_binding`; `a_u_d`'s `terrain_binding` override gains `or floor_binding`;
  `h_ref`-follows-measured gains `floor_binding`; `a_u_goal_s` bypasses the `goal_jerk_*` ramp
  (U27) whenever `terrain_binding`/`floor_binding`/`pedal_binding` is true, tracking `a_ref_final`
  directly instead of being slewed toward it; `floor_binding = false` added to `law_init_at_take`'s
  defaults (co-moving field, no falling-edge return state, per U28); `floor_binding` added to the
  per-frame trace line and the `fc_floor_binding` status JSON field (beyond the plan's own text —
  see Notable Discoveries).
- `aircraft-layer/tests/test_flight_control_law.py` — see Tests Added below.
- `docs/acceptance/2026-11-28-bl16-lv2-rework-card.md` — addendum: `floor_binding` now backstops
  this card's "never below the floor" criterion; what to watch for if it engages mid-break.
- `docs/acceptance/2026-11-28-bl16-lowspeed-yaw-card.md` — addendum: the pedal-ease-exit crossing
  this card's own row 4 was written to probe is now closed by `floor_binding`; measured numbers,
  and what a continued sag past `floor_binding = true` would mean.

### Deviations from the plan's literal text (flagged per the Implementer brief)

1. **The trigger requires `sink_now > 0.0`**, not only the margin comparison the plan's pseudocode
   states. Without it, the trigger also fires whenever already below `floor_for_arrest` with NO
   sink at all (`stopping_margin_m` is then exactly `0.0`, so the comparison degenerates to the
   trivial `h_m < floor_for_arrest`) — a case the plan's own text never names as something this
   mechanism is meant to catch, and the ordinary shaper already handles on its own (`alt_goal_agl`
   is already floored at `f_eff`). Binding there anyway sets `a_required = 0.0` (0² over anything)
   and, via the `h_ref`-follows-measured branch, **freezes the vertical reference at the floor
   forever** — worse than doing nothing.

   Found by running the full suite (not assumed): two **pre-existing, unrelated** regression tests
   broke — `TestM3FloorDerivation::test_baro_goal_whose_agl_equivalent_is_low_floors_at_the_floor`
   and `TestEngineRpmGatedCollectiveSchedule::test_schedule_tapers_the_increase_when_engine_rpm_is_
   spooled_down` — both of which start below the floor at rest (zero sink) by construction. An
   earlier fix attempt (`a_ref_final = math.max(a_required, a_ref_h)`, keeping the bare trigger)
   fixed both but was itself wrong in a subtler way: it compared the non-negative `a_required`
   against `a_ref_h`, which legitimately goes *negative* during ordinary, healthy
   critically-damped deceleration as the shaper approaches its own goal — spuriously re-engaging
   `floor_binding` and re-pinning `h_ref` to a frozen `measured.h_m` every time that happened,
   which is why `TestM3FloorDerivation`'s own frozen-sensor test only reached 17.8 m instead of 40
   within its own tolerance. `sink_now > 0.0` is the narrower, correct fix: at the trigger's own
   boundary (margin exactly equal to the stopping distance) `a_required` equals `alt_accel_cap`
   exactly, so the hand-off from the ordinary shaper to this mechanism stays continuous.

2. **`fc_floor_binding` added to the status JSON and `floor_binding=%s` added to the per-frame
   trace line** — not asked for in the plan's own text (which is silent on wire/trace exposure for
   this field), added only because both acceptance cards this task updates explicitly ask the
   pilot to watch the mechanism engage, and there was otherwise nothing to read it from. Same
   posture/pattern as the existing `pedal_binding`/`terrain_return` fields.

Both are reported here rather than folded in silently, per the Implementer brief's "label anything
beyond it."

### Tests Added
- `TestLV2ReworkRealAircraftNeverCrossesTheFloor::test_a_developed_sink_at_a_low_margin_entry_is_
  still_arrested_at_the_floor[-6.0/-8.0/-10.0]` — replaces the `xfail(strict=True)` break-case test;
  parametrized sweep, measured minima 4.93 m / 2.24 m / 1.00 m clear of the floor (uncapped
  mechanism; the old cap-at-5.0 design measured +0.0125 m at −8 m/s only).
- `TestFloorProtectionGeneralCase` (new) — the non-break general case the established-sink fix's
  own Q1 investigation measured but never committed as a test: `-6/-8/-10` m/s at 70 m entry
  commanded straight at the floor (sub-decimetre residuals, −0.04/−0.07/−0.10 m), plus a 250 m
  generous-margin non-engagement check (`floor_binding` never fires, margin stays > 100 m).
- `TestPedalCeilingNeverCrossesTheRealFloor::test_real_aircraft_height_never_drops_meaningfully_
  below_the_floor[55.0/80.0]` — replaces the `xfail(strict=True)` pedal-ease-exit test; both
  entries now clear within ~0.1 m (was ~+3.5 m / ~−24 m crossings).
- `TestPedalCeilingEase::test_floor_binding_subordinates_pedal_binding` (new) — extends the
  existing terrain-subordination test: `floor_binding` and a near-ceiling pedal demand both true
  at once, `pedal_binding` stays false.
- `TestFloorProtectionTerrainUncapped` (new) — a deliberately extreme, close/steep terrain point
  proving the uncapped branch engages (`w_ref` reaches the full `w_floor` in one step, where the
  old always-capped formula could move it by at most `alt_accel_cap * dt`).
- `TestFloorProtectionBypassesGoalJerkRamp` (new) — U27: a near-hover (`lambda = 0.3`) floor-
  binding scenario where `a_u_goal_s` reaches the full uncapped demand in one step rather than
  being slewed by `goal_jerk * dt`.
- `TestFloorProtectionRoutineNoOp` (new) — a "climb 300"/"speed 250" routine command from level
  cruise never engages `floor_binding`/`terrain_binding` and converges on the commanded goal.

### Checks
(aircraft-layer/ only — the sole subproject touched)
- `ruff format --check src tests dcs-export`: pass (after one `ruff format` run; see Notable
  Discoveries for an unrelated file it also touched, reverted)
- `ruff check src tests dcs-export`: pass
- `cd aircraft-layer && mypy src`: pass (29 source files, no issues)
- `luac5.1 -p` over every `dcs-export/*.lua`: pass
- `pytest tests/test_flight_control_law.py -q`: 175 passed
- `pytest tests -q` (full aircraft-layer suite): 1375 passed in ~131 s

### Notable Discoveries
- Running `ruff format .` over the whole subproject (rather than the touched files only)
  reformatted one unrelated, out-of-scope file (`research/2026-10-06-unit-id-join-reduce.py`,
  pre-existing drift). Reverted via `Edit` back to its committed form (a `git checkout --` on it
  was refused by this repo's own safety hook, since it was the only dirty path at that moment —
  correctly, per that hook's own purpose) rather than left in the diff; scope checks should run
  `ruff format --check <touched paths>`, not a bare `.`, to avoid this.
- `floor_binding`'s own sign/degeneracy (above) is exactly the kind of "wider surface than the
  branch name suggests" risk the plan's own Risks section names — confirmed concretely by the two
  pre-existing test breaks, not merely asserted.
- `break_release` is **not** forced to `0.0` by `floor_binding` (unlike the superseded
  established-sink design's own step 1). The final "needed means needed" section's own text only
  specifies two downstream edits (`a_u_d`, `h_ref`); `break_drop` (D.3) and `recovery_phi_scale`
  (D.4a) are left keyed to `break_release`'s own natural value during a break, confirmed by
  re-reading that section closely before implementing — flagged here since it is easy to miss on
  a casual read of the two sections together.
