### Review Summary

Context: Petrobrain is a hobby add-on for the DCS World flight-simulation video game (Mi-24P,
AI copilot "Petrovich"). Nothing reviewed here controls real hardware; "collective", "pedal",
"stick", "break", "torque" below are simulated Mi-24P systems.

Reviewed "Fly it like the pilot (2026-11-30)" (`plans/flight-lift-vector/plan.md`) against
`plan.md`'s amendment text (sections A–G, the F-addendum, the plan-check resolution, U29–U32),
`alignment.md`'s two 2026-11-30 checks, `implementation-fly-like-the-pilot.md`, the sortie-10
pilot reference note, and the sortie feedback doc. Commits: `67650795` (profile constants),
`767a82b9` (law changes), `4438678f` (tests), `26c132e3` (implementation notes/agent-memory),
`c882a828` (toy-plant-gate direction recorded). Base-sha note: the worktree's own `HEAD`
(`7b7919df`) was unrelated to the expected tip's lineage and not an ancestor of it (confirmed via
`git merge-base --is-ancestor`), so per the task's fallback I checked out `c882a828` directly on
branch `review-fly-like-pilot` rather than fast-forwarding.

**Checks run, this pass:** `ruff format --check` (90 files, all formatted), `ruff check` (all
passed), `cd aircraft-layer && mypy src` (clean, 29 files), `luac5.1 -p` on every `dcs-export/*.lua`
and `dcs-export/Petrobrain/*.lua` (clean), `pytest aircraft-layer/tests -q` (**1426 passed, 0
failed**).

**Deviation already flagged by the Implementer, endorsed here.** Step 1 of the plan's own
Implementation Plan ("Plant first" — build `_COUPLED_FLIGHT_PLANT_LUA` and its reproduce-the-named-
defects gate) was not built. The user's own mid-build direction ("we cannot hope to match DCS
simulation and should not try to... a tool to test that behaviour is about correct with a model
that is simplified") loosens this to a qualitative bar, and the Implementer's substitute evidence
(`c882a828`'s own commit message, and the "Toy-plant gate, revisited" section of the implementation
notes) satisfies that qualitative bar for sorties 7 and 8, and explicitly reports sortie 6's pitch
ringing as "not modelled, DCS flight is the check" rather than quietly skipping it. This is the
right call under the loosened direction and not a required fix.

### Required Fixes

- **The plan-check resolution's own test is missing.** `plan.md`'s "Plan-check resolution (main
  loop, 2026-11-30)" states, as the fix for `alignment.md`'s Finding 1 (U31's `alt_accel_cap_fast_
  mps2` moving `floor_binding`/`terrain_binding`'s own trigger thresholds, not just the routine
  value): *"Test: a sustained descent toward the floor at ~250 km/h with U31 active engages
  `floor_binding` at the same height as with U31 off."* The code-side decoupling IS built and
  correct — `flight_control.lua` L1334–1360 computes `alt_accel_cap_routine` (the U31-scheduled,
  brisker value) separately from the unscheduled `alt_accel_cap`; `alt_accel_cap_routine` feeds only
  `a_ref_h`'s clamp (L1711) and `w_ref_ceiling` (L1978), while `stopping_margin_m` (L1788,
  `floor_binding`'s own trigger) and `a_ref_terrain_capped` (L1846, `terrain_binding`'s own trigger)
  both still read the original `alt_accel_cap`. I confirmed this by reading the four call sites
  directly, matching `alignment.md`'s own line numbers for the pre-fix state. But grepping
  `test_flight_control_law.py` for every `TestFlyLikeThePilot*` class and for `alt_accel_cap_fast`
  turns up no test exercising the claim itself — no scenario descends toward the floor at ~250 km/h
  with `alt_accel_cap_fast_mps2` at its shipped 2.0 and compares the engagement height against the
  same run with it at 1.0 (bit-identical, per the Tuning section's own `test_cap_at_speed_bit_
  identical_when_off`, which checks the *reference*, not the *trigger*, is unaffected when off — a
  different claim). This is exactly the class of check this role is instructed to verify by
  grepping for the new mechanism's own call site, not the file list: the plan's text reads as done
  (a named fix, a named test, a named card block), the code fix is genuinely done, and the test is
  not. Required: add the test the plan-check resolution names — a sustained ~250 km/h descent
  toward the break/terrain floor with `alt_accel_cap_fast_mps2` active vs. inactive, asserting
  `floor_binding` (and/or `terrain_binding`, whichever the scenario trips) engages at the same
  height in both. This is a correctness/completeness gap on a protective trigger, under "Sane
  values, always" (protective ranked above routine) — not a style nit.

### Optional Refinements

- **`law_pedal_feedforward_rate`'s collective term multiplies `u_c_rate` with no finite check**, the
  same exposure `test_nan_ias_gives_zero_stick_coefficient` found and fixed for the stick term in
  this same batch (Notable Discovery 4, implementer's own notes: `0 * NaN` is `NaN`, not `0`). The
  Implementer flagged this explicitly as "not a regression" (the old single-coefficient term had the
  same exposure) and left it for whoever next touches the path. Since both terms were touched in
  this same batch and the fix pattern (`law_is_finite(u_c_rate)`) already exists right next to it,
  this is a one-line, low-risk improvement worth taking now rather than carrying forward — but it is
  pre-existing exposure, not a new defect this amendment introduced, so I am not blocking on it.
- Consider naming `TestClimbKickThenSettle`/`test_climb_kick_then_settle_beats_the_pre_amendment_
  creep`'s own overshoot gap (implementation notes: "overshoot specifically is not separately
  asserted") in the card's block E explicitly as a live-only check, so it is not lost between here
  and the flight.

### Judgment on the two flagged items

**Flag 1 — floor margin, `TestLV2ReworkRealAircraftNeverCrossesTheFloor`, the −8 m/s row.**
Corrected mid-review by the coordinator: the −8 m/s row did not shrink from ~2.24 m to a ~2 cm
crossing as a "margin update" — it is a loss of ~2.3 m of margin, with the floor now crossed by
~2 cm (`min_expected_margin` relaxed from 1.0 to −0.03 to match). The implementer's root-cause
account holds up on reading: `floor_binding` is active from frame 1 in this row (margin 30 m <
the sink's own 32 m stopping distance), so `w_hold = 0` throughout in both the old and new
mechanism — item 1's own hold/window is not the cause. The OLD D.3 mechanism subtracted
`break_release * break_drop` from `u_c_ff` even while `floor_binding` was already true (a
pre-existing bug), and that bug's own slow unwind happened to add just enough extra collective to
arrest this one scenario's sink before this amendment raised `break_collective_drop_frac`/
`break_drop_speed_high_kmh`. Removing the bug (which item 1 does correctly — `w_hold` is zero under
`floor_binding`, as it should be) removes that accidental assist, exposing that the floor's own
vertical-arrest gain (`k_collective` 0.08) alone is slow against this toy plant's undamped vertical
response. That account is consistent with the code (`w_hold`'s own zeroing condition) and not
something item 1 introduced.

The user has since twice overridden my own flag-this-as-a-blocker instinct on this point, in both
directions of this review's own escalation: first, verbatim, *"2.3 m is insignificant"* — withdrawing
any requirement to fix the floor arrest gain now, with the relaxed `−0.03` expectation standing as
long as the docstring explains it (which it does, at length, in the test's own docstring). Second,
a standing tolerance rule recorded for this feature, verbatim: *"Altitude tolerances: goal is to
maintain set altitude, but a temporary 10% deviation of AGL is acceptable."* At the test's own 70 m
AGL entry / 40 m floor scenario, a ~2 cm crossing is a small fraction of 1% of AGL — inside that
tolerance by a wide margin, consistent with the user's "insignificant" call. I record both directly
rather than substitute my own judgment: **no fix required on this row.** The Implementer's own
recommendation (a live flight at this compound case, and Architect considering the floor's vertical
gain independently of this amendment) stands as a sensible, non-blocking follow-up, not a condition
of merge.

**Flag 2 — the one-way window locking an elevated post-rescue collective for the rest of a long
break.** This is a real, implementer-flagged architectural gap, confirmed by reading the code: once
`floor_binding`/`terrain_binding`/`pedal_binding` raises the collective during a rescue and then
clears (margin restored), the one-way window re-opens (none of the three flags any longer true,
`break_s_turn_peak` still ≥ 0.95, `s_turn` still within 0.02 of peak) and from that point the window
clamps any *negative* candidate rate to 0 again — so the rescued, elevated collective cannot be
handed back down to the hold trajectory for the remainder of the break, only forced down again by a
fresh protective trigger. Under "sane values, always" (protective ranked above routine, but a
protective need must be real before it is acted on, and must stop being acted on once it is not
real), this is the second half of that rule, not the first: the ranking that matters here is not
protective-vs-routine at the moment of rescue (which is handled correctly — the rescue itself is
rank-2, unclamped, as it should be) but what happens *after* the need has passed, where the window
has no mechanism to recognise "the real need is gone" and instead treats "was once protective"
as a standing license to stay high. An elevated collective held longer than needed is the safe
direction for height, but it means Petrovich flies faster than entered / holds more collective than
the break's own hold trajectory calls for, for the rest of a long break, for no reason tied to a
current need — which is exactly the shape "a need must be real" warns against, just on the
conservative side rather than the dangerous one.

This is not a safety defect in the sense of crossing a floor or exceeding a limit — it fails safe,
not unsafe — so I do not think it blocks this merge. But it is a real behavioural deviation from
the plan's own stated intent ("I don't oscillate it," not "I never come back down"), it is
implementer-flagged as a genuine open design question the plan's text does not address, and it
compounds with every future break that happens to pass through a protective rescue. **This needs
the user's call, not mine, on timing:**

- **Question for the user:** should a break's collective be allowed to hand back down to the hold
  trajectory once a protective rescue's own need has passed (margin restored, same break still
  active), rather than staying pinned at the rescued value for the rest of the break? **My
  recommendation: acceptable to ship as-is for the next flight test** — it is implementer-flagged,
  conservative (errs toward more height, not less), bounded to the rest of one break (ends at
  roll-out, which still happens), and the toy-plant scenario that surfaces it needs an undamped,
  unrealistic plant held for an unusually long time to show it at all (real DCS flight, and the
  real floor-arrest gain discussed under Flag 1, will behave differently). If card block A, C, or I
  shows a break staying noticeably high after a rescue clears, that is the live signal to revisit it
  as a named follow-up rather than guessing now.

### Checklist items verified

- **Tuning constants** — every new `flight_profile.lua` constant (`break_collective_drop_frac`
  0.25→0.55, `break_drop_speed_high_kmh` 180→220, `k_pedal_from_collective_rate_fast`,
  `k_pedal_from_speed`, `k_stick_from_collective`, `stick_coupling_ref_kmh`/`_zero_kmh`/`_max_scale`,
  `yaw_hold_full_kmh`/`_off_kmh`, `k_vff_climb`/`_descent`/`_a`, `vff_max`/`_min`,
  `collective_ff_rate_max_per_s`, `alt_accel_cap_fast_mps2`/`_kmh`) carries a sourced comment naming
  the sortie/regression it comes from and a stated range, matching this subproject's documented
  no-loader posture (root `CLAUDE.md`: "outside body-layer the loader does not exist").
- **NaN/inf guards** — `law_is_finite` checked at every new float read from outside the function's
  own closed internal state (IAS for the stick coefficient, `λ` for the pedal blend, `dv_m_kmh_dt`
  for the speed-pedal term, the vff target). One pre-existing gap noted above as optional, not
  required.
- **`law_update` local count** — confirmed by `luac5.1 -l -p`: 176 locals (5 params, 133 slots, 12
  upvalues) against Lua 5.1's 200-local ceiling. Matches the task's own figure.
- **New `dbg_*` trace fields** — `break_hold_w`, `u_c_hold`, `s_turn`, `s_h`, `one_way`,
  `stick_ff_rate`, `pedal_speed_ff`, `w_yaw`, `vff_target`, `u_c_vff`, `vff_gate` all appended after
  the existing `ias=` field in `format_trace_line`, confirmed by reading the format string and the
  argument list together.
- **No leftover tuning-sweep/fitting code** — grepped the diff for `sweep`/`fit(`/`scipy`/
  `curve_fit`/`optimi`; none found.
- **Pedal domain, no double-applied bias** — the new collective/speed pedal feed-forward terms are
  rate terms into the law-domain `t_y` integrator, never a write-domain value; the F-addendum's own
  three claims (hover_pedal_band gates only on a commanded heading change, the integrator clamp is
  the live ceiling with no bias subtracted, pedal_binding's ease requires genuine near-ceiling) were
  already true in the shipped code per the Implementer's own Notable Discovery 3, and I confirmed
  the clamp/gate code directly (no `- 0.32` or similar subtraction anywhere in the new or touched
  pedal path).
- **Co-moving fields** — `break_entry_u_c`/`break_s_turn_peak` cleared on every non-break transition
  and carried forward (not re-snapshotted) on a re-break, matching the plan's own table; confirmed in
  `law_apply_goal` and by `TestFlyLikeThePilotBitIdenticalOutsideABreak`/`TestFlyLikeThePilot
  BreakSetAndHold`.
- **Whole-plan-check Finding 2** (F-addendum claims "stated, not yet built") is resolved: the
  Implementer confirmed in code (not just asserted) and added `TestFlyLikeThePilotHoverDeparture
  FullRightPedal`.

### Verdict

**CHANGES REQUIRED** — one required fix: add the plan-check resolution's own missing test (the
~250 km/h floor/terrain-trigger-same-height-regardless-of-U31 check). Everything else — the code's
own decoupling fix, the two flagged margin/lock-up items (resolved above per the coordinator's and
the user's direction), the constants, guards, trace fields, co-moving fields, and the full
format/lint/type/test suite — is sound. This should be a small, fast loop back through Implementer
→ Reviewer, not a reopening of the amendment.

### Review Confidence

Full read of `plan.md`'s amendment section (Design Overview through Decisions Requiring User Input),
`alignment.md`'s two 2026-11-30 checks, `implementation-fly-like-the-pilot.md`, and the changed
code (`flight_control.lua`'s new helpers, `law_apply_goal`/`law_update` sites, `format_trace_line`,
`flight_profile.lua`'s new constants) and tests (`TestFlyLikeThePilot*`, the two flagged
`TestLV2Rework*` rows). Spot-checked rather than fully read: the toy-plant-driver bodies for every
pre-existing `TestLV2Rework*`/`TestLV2HeightGivesFirst` test the implementer touched (confirmed the
touched ones' own stated reason for the edit, not every line of every driver string) — low risk,
since the full test suite (1426 tests) passed and the touched classes' own docstrings name what
changed and why.

---

### Re-review (fix round)

Context: Petrobrain is a hobby add-on for the DCS World flight-simulation video game (Mi-24P, AI
copilot "Petrovich"). Nothing reviewed here controls real hardware; "collective", "pedal", "floor",
"terrain" below are simulated Mi-24P systems.

Range reviewed: `817ea5fd..148b8df9` (one commit, `148b8df9` — "BL-16 fly-like-the-pilot fix round:
U31 trigger-decoupling test, pedal NaN guard"). `817ea5fd` is a plan-check doc commit only, already
covered by the prior pass. Inputs: `implementation-fixround-2026-11-30.md`, `plan.md`'s "Plan-check
resolution (main loop, 2026-11-30)" section, this file's own prior required fix.

**Base-sha note.** This worktree's `HEAD` (`7b7919df`) was neither an ancestor of `148b8df9` nor
the reverse (confirmed with `git merge-base --is-ancestor` both directions), so per the task's
fallback I checked out `148b8df9` directly on branch `review-fixround` rather than fast-forwarding.

**1. `TestFlyLikeThePilotU31DecouplesTriggersFromRoutine`.** Read `flight_control.lua` directly:
`stopping_margin_m` (L1792) still reads the unscheduled `alt_accel_cap`, not `alt_accel_cap_routine`
(L1357) — confirms the plan-check resolution's decoupling is intact. I reproduced the implementer's
red/green claim myself rather than trusting the report: temporarily changed L1792 to read
`alt_accel_cap_routine` (the exact re-coupling the test exists to catch) and re-ran only this test —
it failed on `assert saw_on == "true"` (the U31-on run never engages `floor_binding` within the
400-step window at the scheduled 2.0 cap, exactly as the implementation notes describe), reverted,
and confirmed the file's checksum matched before and after. Against the shipped code the test
passes, and passes as part of the full suite. The test genuinely exercises the trigger's own call
site, not a restatement of the routine-side bit-identical test — required fix satisfied.

**2. Dropped `terrain_binding` companion.** Read `a_ref_terrain_capped`'s call site (L1849–1856):
the clamp bound is always the unscheduled `alt_accel_cap`, and the branch that follows
(`a_ref_final = law_clamp(..., -protective_accel_cap_mps2, protective_accel_cap_mps2)`) overrides
with the protective ceiling (5.0) once triggered — so distinguishing a 1.0-cap trigger from a
2.0-cap trigger needs the raw `(w_floor - w_ref)/dt` demand to land strictly between those two
values, not merely exceed the lower one. The implementer's account that realistic ridge inputs
at 250 km/h saturate past both is physically plausible given `law_terrain_w_floor`'s look-ahead
formula and is explained in the file's own comment, dated and attributed to a specific probe (not
asserted without reason). The user's standing direction is that the toy plant stays simple and
qualitative — a hand-iterated terrain point built solely to land between two cap values is plant
engineering, not a cheap test. **Acceptable to drop**, documented in place rather than silently
missing; not a required fix.

**3. `law_pedal_feedforward_rate`'s `u_c_rate` finite guard.** The diff
(`if collective_enabled and law_is_finite(u_c_rate) then`) mirrors the existing stick-term guard
exactly. Reproduced the test's own red/green independently: reverted the guard, re-ran only
`test_nan_u_c_rate_gives_zero_pedal_collective_feedforward` — failed (`t_y` came back `nan`, not
`0.0`), restored, checksum matched. The test's own `u_c_rate_is_nan == "true"` assertion confirms
the leak path is actually exercised (not a vacuous pass from `collective_enabled` being false or
similar). Meaningful test, correct fix.

**4. Nothing else changed.** `git diff 817ea5fd..148b8df9 --name-status` shows exactly three
files: `flight_control.lua` (the guard), `test_flight_control_law.py` (the two tests), and the new
`implementation-fixround-2026-11-30.md`. Matches the implementation summary's own "nothing else
touched" claim.

**Checks, this pass** (aircraft-layer only; no `.venv` in this worktree, ran against
`/Users/sg/Code/DCS-petrobrain/aircraft-layer/.venv/bin/`): `ruff format --check src tests` (90
files, all formatted), `ruff check src tests` (all passed), `mypy src` (clean, 29 files), `luac5.1
-p` on every `dcs-export/*.lua` and `dcs-export/Petrobrain/*.lua` (clean), `pytest tests -q -n
auto` (**1428 passed, 0 failed**, matching the task's expected count).

#### Verdict

**APPROVED.** The one required fix from the prior pass is built and verified by independent
mutation, not just read; the dropped companion test is documented and acceptable under the user's
own toy-plant direction; the optional pedal guard was taken and is correctly tested; nothing else
in the batch changed. Ready for Security's deep analysis / DoD per the standard sequence.

#### Review Confidence

Full read of the one commit's diff (`flight_control.lua`, `test_flight_control_law.py`,
`implementation-fixround-2026-11-30.md`) and the relevant call sites in `flight_control.lua`
(`stopping_margin_m`, `a_ref_terrain_capped`, `law_pedal_feedforward_rate`). Both new tests'
red/green claims were reproduced independently by mutation (not merely read), each reverted with a
`shasum` check before/after. Full subproject check suite run and passing.
