### Implementation Summary

Fix round 2026-11-30, addressing `review-2026-11-30-fly-like-pilot.md`'s required fix (the
plan-check resolution's own missing test) and its one optional-but-cheap refinement (the pedal
term's unguarded `u_c_rate`). Nothing else touched — the user's standing decision on the post-
rescue one-way collective lock (ship as-is) and the two already-judged flags (floor-margin
relaxation, the lock-up question) are unchanged.

Video game add-on context: Petrobrain is a hobby add-on for the DCS World flight-simulation
video game; "collective", "pedal", "floor", "terrain" below are simulated Mi-24P systems in a
game, nothing here touches real hardware.

### Files Changed

- `aircraft-layer/dcs-export/Petrobrain/flight_control.lua` — `law_pedal_feedforward_rate`'s
  collective term now requires `law_is_finite(u_c_rate)` before multiplying it (same guard the
  stick term already had), so a non-finite `u_c_rate` (e.g. from an upstream non-finite
  `measured.w_mps`) can no longer leak a NaN pedal rate through a zero coefficient. Pre-existing
  exposure, not a new defect — flagged as optional by the review, taken now since the fix pattern
  already sits right next to it.
- `aircraft-layer/tests/test_flight_control_law.py` —
  - `TestFlyLikeThePilotU31DecouplesTriggersFromRoutine::test_floor_binding_engages_at_the_same_
    height_regardless_of_u31` (required fix): the plan-check resolution's own named test. A
    sustained ~250 km/h descent with an already-established -8 m/s sink at a 30 m margin (70 m
    AGL entry, 40 m floor) runs twice against the shipped profile — once as shipped (U31 on,
    `alt_accel_cap_fast_mps2` 2.0) and once with that field forced equal to
    `alt_accel_cap_mps2` (U31 off, same "off" technique the Tuning section's own bit-identical
    test uses) — and asserts `floor_binding` first engages at the same `measured.h_m` in both.
  - `TestFlyLikeThePilotPedalStickFeedforward::test_nan_u_c_rate_gives_zero_pedal_collective_
    feedforward` (optional fix's own test): a non-finite `measured.w_mps` is confirmed (via
    `dbg_u_c_rate`) to propagate into `u_c_rate` itself, and `state.t_y` is asserted finite
    afterward — mirrors `test_nan_ias_gives_zero_stick_coefficient`'s shape for the sibling term.
  - A one-paragraph comment after the floor test records why a `terrain_binding` companion
    (the review's "second assertion ... if cheap" suggestion) was attempted and dropped — see
    Notable Discoveries below.

### Tests Added

- `test_floor_binding_engages_at_the_same_height_regardless_of_u31` — the required fix's own
  test, described above.
- `test_nan_u_c_rate_gives_zero_pedal_collective_feedforward` — the optional fix's own test,
  described above.

### Red/Green Verification (not committed)

- **Floor test.** Temporarily changed `stopping_margin_m` (flight_control.lua L1788) to read
  `alt_accel_cap_routine` instead of the unscheduled `alt_accel_cap` (the exact recoupling the
  plan-check resolution exists to prevent). The new test FAILED on `assert saw_on == "true"` —
  the U31-on run never engaged `floor_binding` at all within the 400-step window (the scheduled
  2.0 cap at 250 km/h computes a 16 m stopping distance, below the 30 m margin, so the trigger
  that fires immediately at the unscheduled 1.0 cap never fires at 2.0 here), while the U31-off
  run still engaged at the entry height. Reverted; `shasum` of `flight_control.lua` matched
  before and after the probe.
- **Pedal/NaN test.** Temporarily removed the new `law_is_finite(u_c_rate)` guard (reverting the
  `if collective_enabled then` line to its pre-fix form). The new test's own `t_y` assertion
  failed (`t_y` came back `nan`, not `0.0`). Reverted; `shasum` matched before and after.

### Checks

(aircraft-layer/ — the only subproject touched; no `.venv` in this worktree, ran against
`/Users/sg/Code/DCS-petrobrain/aircraft-layer/.venv/bin/`)

- `ruff format --check aircraft-layer/src aircraft-layer/tests`: pass (90 files)
- `ruff check aircraft-layer/src aircraft-layer/tests`: pass
- `cd aircraft-layer && mypy src`: pass (29 files, clean)
- `luac5.1 -p` on every `dcs-export/*.lua` and `dcs-export/Petrobrain/*.lua`: pass
- `pytest aircraft-layer/tests -q -n auto`: **1428 passed** (1426 before this round + 2 new)

### Notable Discoveries

- **The `terrain_binding` companion is not cheap, contrary to how it reads in the review.**
  Probed directly (luajit, not committed): every realistic ridge fed through `measured.terrain`
  at 250 km/h (ridge height 105–150 m, 1 km ahead) produced a raw terrain demand so far past
  *both* the unscheduled (1.0) and the hypothetically-recoupled (2.0) `alt_accel_cap` that the
  trigger always takes the UNCAPPED override branch (bounded by `protective_accel_cap_mps2`,
  5.0, unrelated to either cap) in every case tried — so a test built on any of these would show
  identical output between U31-on/off in a deliberately-broken probe too, which I confirmed:
  patching the field used in `a_ref_terrain_capped` to a nonexistent measured field (so `w_floor`
  stayed `nil` and the whole branch was skipped) still passed, for the wrong reason — the vacuous
  "nothing happens" shape the project's own review guidance warns against. Distinguishing the two
  caps needs the raw `(w_floor - state.w_ref) / dt` to land strictly between 1.0 and 2.0 m/s²,
  which the look-ahead's own distance/time-to-reach formula (`law_terrain_w_floor`) does not land
  on without hand-iterating toward a specific terrain point — not cheap with the existing
  helpers, so it was dropped rather than shipped as a tautology. Recorded in the test file's own
  comment for whoever next touches this trigger.
- Plan-aligner's test-impact check (role instruction 1b): grepped `test_flight_control_law.py`
  for every class/test the plan or review named — `TestFlyLikeThePilot*`,
  `TestLV2ReworkRealAircraftNeverCrossesTheFloor`, `alt_accel_cap_fast` — before writing anything,
  confirming the review's own account (no test existed) and that no other test already covered
  this claim under a different name.
