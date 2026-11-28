### Review Summary

Video game add-on context: Petrobrain, a DCS World Mi-24P flight-simulation add-on; "floor",
"pedal", "collective" below are simulated cockpit/flight-law systems in a game, nothing reviewed
here touches real hardware.

Reviewed on branch `review-batch` (created at tip `bd9a29b3`, off `fix/bl16-flight-epoch-bound` /
`feature/bl16-lift-vector-law`) — four commits: `99a4f8df` (the reviewer's required real-aircraft
floor test, closing `review-lv2-rework.md` Required Fix 1), `40ab8c8d` + `77ff7295` (low-speed yaw
authority amendment), `bd9a29b3` (floor protection — "needed means needed"). Read in full: both
plan sections (`plan.md` "LV-2 rework — established-sink floor fix", "Floor protection — needed
means needed", "Low-speed yaw authority amendment" with its "Pedal-ceiling domain correction"),
`alignment.md`'s relevant goal/plan checks, `explore-notes.md`'s "Low-speed yaw authority
explore" and "Floor fix and the acceleration caps", both implementation logs
(`implementation-lowspeed-yaw.md` including its round-2 addendum, `implementation-floor-
protection.md`), both acceptance cards and their post-hoc addenda. Read the production diff in
full for all four commits (`flight_control.lua`, `flight_profile.lua`, the Python schema/belief
files), and the test diffs for the new/changed classes. Ran the checks myself rather than trusting
the logs' own numbers.

**1. R1's required fix is closed, and closed honestly.** `99a4f8df` adds
`TestLV2ReworkRealAircraftNeverCrossesTheFloor`, driving the *real* integrated plant
(`measured.h_m`/`w_mps`) through a full RELEASED→RECOVERING cycle — exactly what the prior review
found missing — and it found a real crossing (~7.8 m at −8 m/s, ~22.5 m at −10 m/s), committed as
`xfail(strict=True)` rather than silently patched. `bd9a29b3` later turns that same test into a
passing, parametrized sweep (−6/−8/−10 m/s, measured minima 4.93/2.24/1.00 m clear) by building the
mechanism the finding called for. Every floor test that matters for safety (break case, general
non-break case, pedal-ease-exit case) now integrates the real aircraft, not a static `measured`
table — I re-ran the relevant classes directly and confirm the numbers in the logs.

**2. Protective demands genuinely bypass the routine caps and the jerk ramp; routine commands are
unaffected.** In `law_update`: `floor_binding`'s `a_required` is never re-capped against any
profile constant (confirmed — no `min()`/`law_clamp()` wraps it); terrain's own demand is replaced
by the *uncapped* `(w_floor - state.w_ref)/dt` once its capped trigger fires, while the trigger
comparison itself stays capped-vs-capped (so an ordinary, well-warned terrain climb is provably
unaffected — `TestFloorProtectionRoutineNoOp` and the regression suite confirm). The `a_u_goal_s`
jerk ramp is bypassed outright (`if lambda >= 1.0 or terrain_binding or floor_binding or
pedal_binding then a_u_goal_s = a_ref_final`) per U27, with a dedicated near-hover test
(`TestFloorProtectionBypassesGoalJerkRamp`). Priority order is correct and verified in code and by
test: `pedal_binding`'s candidate gate gains `and not floor_binding` alongside the pre-existing
`and not terrain_binding` (`TestPedalCeilingEase::test_floor_binding_subordinates_pedal_binding`);
`floor_binding` and `terrain_binding` combine by maximum, not by priority, which is correct since
both only ever ask for *more* climb — there is no conflict to arbitrate.

**3. Pedal-ceiling domain correction is implemented as specified.** The near-ceiling comparisons
(`pedal_near_ceiling`, `pedal_margin_frac`) and the speed-up trigger read `state.pedal_total +
write_bias_pedals` (physical domain) against `fc_pedal_ceiling` (also physical domain, measured off
the arg) — confirmed in the diff and in `TestPedalCeilingIntegratorClamp`. Section A's own gate
(ceiling-vs-bias-learner split) correctly needed *no* bias correction, since `p_meas` and `fc_
pedal_ceiling` were already co-domain; the implementation log calls this out explicitly rather than
silently applying a correction that would have been wrong there. The `t_y` integrator is clamped at
`min(profile.pedal_limit_positive, pedal_ceiling_positive - write_bias_pedals)` (and the negative
mirror) — `TestPedalCeilingIntegratorClamp` proves it never winds past the reachable ceiling.
`learn_write_bias` is skipped at the same "at the stop" gate the ceiling learner uses, not only at
`|arg| ≥ 0.999` — `TestPedalCeilingLearner.test_the_pin_does_not_corrupt_the_write_bias` (round 2)
observes `fc_write_bias.pedals` directly via the new test-only accessor and confirms it never moves
under a sustained, non-saturated pin.

**4. λ by forward speed only — implemented, and the actual failure mode confirmed.** `est.lambda =
law_lambda(est.v_g_f, profile)` (was `est.v_g`), matching Finding 2 (a sideways slide kept total
ground speed above the hover threshold during sortie 2's slide, masking the regime). `TestSortieTwo
Replay` (round 2) is honest about what it proves: a **relative** before/after comparison (max
sideslip 79.6°→57.5°, min speed 26.2→48.5 km/h), explicitly *not* an absolute "~10°" bound, with the
implementation log noting the project's own pre-existing `TestLv3RunawayToyPlant` also never asserts
an absolute bound for this scenario class — so this is consistent with existing practice, not a
novel weakening of the evidence bar, and it is reported as such rather than dressed up as more than
it is.

**5. The `sink_now > 0` deviation is sound, and I could not find an unprotected sink-free case
below the floor.** Without it, a frame below the floor with zero sink degenerates to the trivial `h_
m < floor_for_arrest`, which would freeze `h_ref` at the floor forever via the `h_ref`-follows-
measured branch — correctly excluded. I checked the one case this could leave exposed: a sink-free
state below `break_floor`/`f_eff` with no `floor_binding` engaged. `alt_goal_agl` is already floored
at `break_floor`/`f_eff` upstream of this mechanism (`alt_goal_agl = math.max(alt_goal_agl, break_
floor)`, pre-existing M3/break logic), so `a_ref_h` is already demanding climb in that case — the
ordinary shaper, not `floor_binding`, is the right mechanism there, and that is exactly the
boundary continuity the deviation's own comment claims (`a_required` equals `alt_accel_cap` exactly
at the trigger's own edge). Caught by two genuine pre-existing regression tests
(`TestM3FloorDerivation`, `TestEngineRpmGatedCollectiveSchedule`), not assumed.

**6. `pedal_binding` speech wiring is correct; `floor_binding` has none, and none was asked for.**
`decide_pedal_binding_speech` fires only on a `False→True` edge (`TestDecidePedalBindingSpeech`
covers the no-sample, `None→True`-is-not-an-edge, staying-true, falling-edge, and rising-edge
cases), `urgent=False`, reuses the existing speech path — no new channel. No new tunable float was
added to `body-layer`'s `tuning.py`/`defaults.toml` by this batch (the string "Unable to maintain
hover." is fixed, not parameterized), so there is nothing to check against the rendered
`defaults.toml` for this batch — correctly, since every new tunable in this batch lives in
`flight_profile.lua`, which has no `tuning.py` equivalent (stated explicitly in both plan sections
and confirmed by grep: no new `tuning.real/whole/sequence/table` calls in this diff).

**7. The honest sortie-2 replay result is adequate, and both cards say plainly what remains
unproven.** The low-speed-yaw card states up front "Not flown/reviewed yet... treat the whole card
as untested," and both cards' post-hoc addenda describe `floor_binding`'s toy-plant numbers without
overclaiming — the lv2-rework card explicitly says "this should not change anything you see in rows
1–7... it is a safety net," and the low-speed-yaw card's addendum says to flag it if AGL still sags
below 40 m "despite `floor_binding` showing true," i.e. it does not claim the live aircraft is
proven safe, only that the toy-plant defect it previously flagged is now closed by a specific,
named mechanism. This is the right posture for a plan whose own toy-plant caveat (collective-driven,
simplified vertical dynamics) is repeated at every stage.

**8. Decisions U23–U28 are all accounted for, verified by hand.** The mechanical ledger
(`accepted-items-ledger.sh plans/flight-lift-vector`) only reaches U1–U8 — this plan file has
several separate "Decisions Requiring User Input" sections across its ~4,500 lines (one per
amendment), and the script appears to stop at the first one it parses, so U23–U28 are invisible to
it. I read that batch's own section by hand instead: U23 (two constants in two unit-spaces, not put
to the user, settled by the main loop) — built, `pedal_ceiling_ease_accel_mps2` is its own constant
distinct from `collective_ease_rate_near_rpm_warning`. U24 (`pedal_recovery_speed_kmh = 60`, user
verbatim "60 for now") — built, matches the tuning table. U25 (ship E8 turn-rate scaling now, user
verbatim "ship now") — built, `TestPedalCeilingTurnRateScaling`. U26 (accept the residual, re-
evaluated against the uncapped mechanism, user verbatim "2 - yes, accept") — accepted, no refusal
mechanism added, consistent. U27 (YES — bypass the jerk ramp too) — built, see point 2 above. U28
(no return state, recommendation, no behaviour question put to the user) — built as a deliberate
non-build (`floor_binding` has no falling-edge state, confirmed in the Co-moving fields table and
in code). None are silently missing.

Everything beyond the plan's literal text is labelled as such in both implementation logs (the
`sink_now > 0` deviation, the `fc_floor_binding`/`floor_binding` trace exposure, the `measured.
write_bias_pedals` merge site, the test-only `M.debug_get_write_bias_pedals` accessor) — no silent
scope drift found anywhere in this batch.

### Required Fixes

None.

### Optional Refinements

- **The Lua local/upvalue budget re-measurement (plan's own Implementation Plan step 6, "re-measure
  `law_update`'s upvalue count and `flight_control.lua`'s top-level local count with `luac5.1 -l`
  after stage 4, same discipline LV-3 and M3 both recorded") was not re-run or recorded in either
  implementation log** — `implementation-lowspeed-yaw.md` records a `luac5.1 -l -p` GETGLOBAL
  check (a different, narrower check: no leaked global), not the upvalue/local-count numbers; `
  implementation-floor-protection.md` records none of this family at all. `LV-3`'s own log recorded
  concrete numbers (`law_update`: 8/60 upvalues; module-level locals: 124/200). `luac5.1 -p` passing
  on both files (confirmed, re-run myself) already rules out a hard Lua compile-time limit breach —
  Lua errors at compile time past 200 locals or 60 upvalues, so there is no live defect — but the
  project's own stated discipline of tracking proximity to the ceiling as the file grows was not
  followed for this batch. Low cost to add retroactively; not worth reopening the branch for on its
  own (optional).
- **`fc_floor_binding` is exposed on the wire/trace but has no `FlightControlState`-level Python
  field** (unlike `pedal_binding`, which got a schema field and a speech line) — correctly so, since
  neither plan section asked for one and both cards point the pilot at the raw trace log, not the
  API, to watch it. Flagging only so a future reader does not mistake the asymmetry for an
  oversight: it is a deliberate scope boundary, not a gap (optional, no action needed unless a
  future feature wants to read `floor_binding` from Python).

### Verdict
APPROVED

### Review Confidence
Full read. Read all four commits' diffs in full (`flight_control.lua`, `flight_profile.lua`, the
Python schema/belief files, both test files), both plan sections and the plan-check correction, the
relevant `alignment.md` entries, both implementation logs including the round-2 addendum, and both
acceptance cards with their post-hoc addenda. Ran `ruff format --check`/`ruff check`/`mypy src` and
the full non-slow `pytest` suite myself in both `aircraft-layer` (1375 passed) and `body-layer`
(targeted: 396 passed) rather than trusting the logs' own numbers. Verified by hand, against the
code, that the `sink_now > 0` deviation leaves no sink-free case below the floor unprotected
(point 5 above), and that U23–U28 are each built or deliberately not built per the user's own
words, since the mechanical ledger script only reached U1–U8 on this multi-section plan file. Did
not attempt a live DCS acceptance run (no DCS access from this review) — both cards already name
that as outstanding, and the low-speed-yaw card states plainly it has not been flown.
