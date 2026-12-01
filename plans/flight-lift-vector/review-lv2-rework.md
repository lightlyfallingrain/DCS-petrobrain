### Review Summary

Reviewed commit `32a2772a` ("BL-16 LV-2 rework: implement attitude-manoeuvre break, BE6 bank
ease, sink-signal fix") on `review-lv2-rework` (checked out from the stated tip) against the
three plan sections in `plans/flight-lift-vector/plan.md` ("LV-2 rework amendment (2026-11-28)",
"LV-2 rework — BE6 amendment (2026-11-28)", "LV-2 rework — sink signal correction (2026-11-28,
plan check R2)"), `alignment.md`'s BE1–BE10/R1/R2, the implementation log
(`plans/flight-lift-vector/implementation-lv2-rework.md`), and the new card
(`docs/acceptance/2026-11-28-bl16-lv2-rework-card.md`).

This is a video game add-on (DCS World Mi-24P); nothing reviewed here touches real hardware.

**Plan conformance is good.** All three sections (bank 30°, the attitude-manoeuvre collective
redesign D.1–D.4, the roll-out `alt_goal_m` rewrite, the generic anti-windup fix, the BE6
`recovery_phi_scale` easing, and the `measured.w_mps` sink-signal correction in both D.1 and D.4a)
are implemented essentially as specified, with the Implementation Plan steps followed in order.
Everything added beyond the plan's own text (`dbg_break_release`, `dbg_break_drop`,
`dbg_recovery_phi_scale`, `M.law_lift_length_g`) is labelled as such in both the commit message
and the implementation log, in the same posture as the file's existing `dbg_*` fields — no silent
scope drift found. `ruff format --check`, `ruff check`, `mypy src` (from inside `aircraft-layer/`)
and `pytest tests/test_flight_control_law.py` (150 passed) and the full non-slow suite (1345
passed, 128 s) all pass as reported; the one `ruff format` finding (`research/2026-10-06-unit-id-
join-reduce.py`) and one `EXE001` (same file) are pre-existing, outside this diff, and unrelated.
`flight_profile.lua`'s tunables follow the subproject's existing pattern (Lua literals, no `lo`/
`hi` bounds table, since this subproject has no `tuning.py` loader) — correctly not treated as a
boundary-float parse site, since none of the six new constants is read from outside the process.

**But the one safety property the user named as the priority — "not hitting the ground" — is not
verified by any test, and the plan's own test for exactly that property was not built.**
See Required Fix 1.

### Required Fixes

- **No test proves the real, physically-simulated aircraft (`measured.h_m`) ever stays above the
  break floor, and the plan's own test for this was not implemented.** The sink-signal-correction
  section (R2) specifies: *"Test added: a long released break (≥ 30 s, toy plant sinking
  steadily) in which the shaper's reference would have settled before the margin runs out — the
  lead and the bank easing still engage as the real margin shrinks, and the floor is never
  crossed."* What was actually added (`TestLV2ReworkSinkSignalCorrection`) is a single
  `law_update` call against a **static, never-integrated** `measured` table (`state.w_ref` pinned,
  `measured.h_m`/`w_mps` fixed) — it checks that `break_release`/`recovery_phi_scale` read the
  right *signal* for one frame, not that a real, multi-second descent ever stays clear of the
  floor. It is not the test the plan called for, and it does not assert anything about the floor
  being crossed.

  The two tests that *do* assert something about the floor (`TestBreakHeightFloor`,
  `TestLV2BreakFloorIsBreakOnly`) check only `state.h_ref` — the shaper's own internal reference —
  against a `measured.h_m` that is hard-coded and **never advanced by the loop** (confirmed by
  reading the driver: `measured` is built once and the 3000-step loop only calls `law_update`,
  never writes `measured.h_m`/`w_mps`). Their own docstrings candidly report `h_ref` overshooting
  the floor by "~15–17 m… because the collective-saturation side effect that used to bound `|w_
  ref|`… no longer engages for a RELEASED break" — but since `measured.h_m` never moves in these
  tests, they say nothing about whether the *real aircraft* ever does the same.

  The one test with a genuinely integrated vertical plant
  (`TestLV2ReworkReleaseCollectiveOffset::test_the_toy_plant_actually_sinks_with_no_collective_
  saturation`) only exercises the RELEASED phase at a comfortable margin (300 m entry, 200 m
  floor) and asserts monotonic sink / no saturation — it never checks `measured.h_m` against the
  floor at all, and the scenario never runs long enough to reach RECOVERING.

  **This gap matters because of a real coupling the plan does not walk through explicitly:** during
  RECOVERING, `a_u_d = (1 - break_release) * a_u_d_ordinary`, and `a_u_d_ordinary` includes
  `k_alt_error * (h_ref - measured.h_m)`. If `h_ref` has itself overshot below `break_floor` (the
  very property `TestBreakHeightFloor` measures at ~15–17 m in its own forced-goal scenario) by
  the time `break_release` starts falling, this term pushes `a_u_d` *more negative* — i.e. it can
  command *more* descent, not less, at exactly the moment recovery is supposed to arrest the sink.
  Nothing in the diff or the tests rules this out.

  I ran a quick toy-plant probe myself (220 km/h break-away, 300 m entry, 100 m loss budget, the
  same "collective deflection from trim" plant `TestLV2ReworkReleaseCollectiveOffset` already
  uses, extended through RECOVERING): the real margin bottomed at ~14 m above the floor and never
  crossed it in that run. That is reassuring but does not settle the question — the plan's own R2
  finding is specifically about a break *longer* than the shaper's own ~15–25 s settle time (its
  own example: a 31–38 s break-away at cruise), and in my probe the real margin was already
  exhausted by t ≈ 7.5 s, well short of that window, so it never exercised the scenario R2 itself
  flagged as the risk. (The same toy plant also turned out to be numerically unstable past the
  point the break settles — no aerodynamic damping on `w_mps` — so it is not usable, as-is, to
  probe a long released break to the ≥20–30 s mark; whatever test is added for this needs either a
  damped plant or a scenario shaped to reach the floor within the plant's stable window while still
  being long enough to matter.)

  **Fix:** add the plan's own specified test — a physically-integrated plant (reusing
  `TestLV2ReworkReleaseCollectiveOffset`'s technique), run through a full RELEASED → RECOVERING
  cycle long enough that the pre-correction `w_ref`-based signal would have already settled,
  asserting `measured.h_m` (not `state.h_ref`) never drops below `break_floor`/`f_eff`. If that
  test finds a real crossing, this stops being a test gap and becomes a design gap (e.g. `h_ref`
  itself may need clamping at `break_floor`, not only `alt_goal_agl`) — which would need to go back
  through Architect, not be patched locally. Either way, this must be resolved before the card in
  this same card file is flown, since "never below the floor" is one of its own explicit watch
  items (steps 1–3, "height loss ≤ 100 m and never below the floor").

### Optional Refinements

- `TestBreakHeightFloor`/`TestLV2BreakFloorIsBreakOnly`'s docstrings describe the `h_ref` overshoot
  as a property of the reference, which is accurate, but neither test nor its docstring flags that
  `measured.h_m` is static in that scenario and therefore the test cannot speak to real-aircraft
  safety — worth a one-line note pointing at wherever Required Fix 1's new test lives, so a future
  reader doesn't mistake "the floor" tests for having covered this already (optional — the required
  fix's new test is the substantive thing needed, this is just cross-referencing).
- The toy plant's lack of aerodynamic damping on `w_mps` (noted above) is a pre-existing property
  of `TestClimbTakeoverStoppingHeight`'s own technique, not something this pass introduced — flagging
  it here only because Required Fix 1's new test will need to either stay inside its stable window
  or add a drag term; not asking for a general toy-plant rework (optional, out of this review's scope).

### Verdict
NEEDS REVISION

### Review Confidence
Full read of the diff (`flight_control.lua`, `flight_profile.lua`), the three plan sections, the
alignment plan-check entries, the card, and the implementation log; ran `ruff format --check`,
`ruff check`, `mypy src`, the targeted test file, and the full non-slow suite directly rather than
trusting the implementation log's own numbers (all confirmed to match). Also ran an independent
toy-plant probe (not part of the test suite) to sanity-check the floor-crossing question directly
rather than reason about it from the diff alone — reported under Required Fix 1. Did not attempt a
live DCS acceptance run (no DCS access from this review); that remains the card's own job once
Required Fix 1 is closed.
