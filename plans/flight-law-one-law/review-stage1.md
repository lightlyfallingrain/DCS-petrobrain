# BL-B154 Stage 1 ("Hold and take") — review

Video game add-on context: Petrobrain is a hobby add-on for the DCS World flight-simulation video
game; the "law" reviewed here is Lua code that flies the simulated Mi-24P for the player's AI
copilot. Nothing here controls real hardware.

Commits reviewed: `52465987`, `a0c38241`, `d515a978`, `3ada2f70` (`git diff c8359a6f 3ada2f70`).
Inputs: `plans/flight-law-one-law/plan.md` (section 7 Stage 1 row, Implementation Plan item 2 with
Amendment 3's "order inside Stage 1", 1.13's numbers in force, sections 3/5/6, Co-moving Fields),
`plans/flight-law-one-law/alignment.md`, `plans/flight-law-one-law/implementation-stage1.md`.

### Review Summary

Stage 1 builds the whole law (`flight_law_one.lua`, new) behind the existing flag/seam, with the
constants of 1.13, the hand-back (U71/U73), and stops at the bench gate per the plan's own
instruction — two bench cases, (o1) and (o5) at its 1.6 end, do not pass, and per "Amendment 3,
the order inside Stage 1" ("a case that does not pass stops the stage and goes to the user with
its numbers, untuned") the stage correctly stops there rather than tuning its way past the gate or
flying card 1. (c) through (f) were built anyway, correctly reasoned as not depending on the user's
answer. This is the plan's own stop condition working as designed, not an implementation defect.

Checked and confirmed:

- **Today's law is untouched.** The pinned SHA-256 digest test (`test_the_digest_of_todays_law_is_
  unchanged` family in `test_flight_control_one_law_seam.py`) still passes, including its
  tautology check, the trace-on variant, the flag-armed-but-no-`one_law`-block variant, and the
  malformed-module variant. `flight_control.lua`'s only behaviour-visible changes for `law=rules`
  are additive fields on `measured` (new `*_valid` flags, `measured.sig`) that today's law never
  reads, and a trace-line append gated on `fc_law_kind == "one"` only.
- **One construction site.** `grep -n 'state = {' flight_law_one.lua` finds exactly one, in
  `init_at_take` (plan's own instruction, Co-moving Fields: "the Stage 1 review greps
  `flight_law_one.lua` for one before it reads anything else").
- **The hand-back reuses the existing release, not a sixth clear site.** `release_take(reason)`
  (line 5799) already clears `fc_law`/`fc_law_kind`/`fc_law_last_update_t` together; the new call
  site at line 6102-6105 (`fc_law_kind == "one" and fc_law.handback_reason ~= nil`) is the same
  pattern already used for the envelope check (6036) and the held-output check (6171) — no new
  risk introduced.
- **Rank order ("Sane values, always") preserved.** The lift row is appended to `rows` after the
  pitch/roll turning rows with weight `1e-4` (explicit comment: "rank 1 of 'Sane values,
  always'"); the floor's `a_need` overrides the routine height reference's wanted acceleration
  when it binds (`step_wanted`'s `a_need_binds`); `floor_need` returns `0.0` when not sinking —
  "a need must be real" is honoured, not a standing avoidance posture.
- **NaN/inf discipline.** `finite()`/`valid()` gate every signal at the point it is read
  (`read_inputs`), and every function that can receive a missing input returns `nil`/holds rather
  than propagating a stand-in; `clamp()` itself still passes NaN through (matching `law_clamp`'s
  documented behaviour, `AC-B24`) and the code's whole posture is "check finite before clamping,"
  consistent with the comment at the top of the file.
- **1.13's constants match `flight_profile.lua`'s `one_law` block** spot-checked against the
  plan's table: `a_p`/`b_p` 29/30, `a_r`/`b_r` 60/92, `lift_cell`/`lift_cos_min` 6.5/0.5,
  `alpha_level_table`, `rho_s_table`, `alpha_span_deg` 4.5, `f_state_min`/`max` −0.5/1.5, `tau_c_s`
  0.25, `d_down` 0.35, the four hand-back thresholds (30°, 60°, 40 km/h, 6 m/s, 40 °/s, 2.0 s), and
  `step_dt_max_s` 0.05 all present and correct.
- **`snap_speed_mps4` 1.37 and the break row's `a_max`-only multiplier are not undocumented
  deviations.** `snap_speed_mps4 = g × nose_accel_max_deg_s2 / DEG = 9.81 × 8 / 57.296 ≈ 1.369`,
  which is exactly the pattern 1.11 already uses for `jerk_speed_mps3` one derivative down — a
  sound extension, not an invented number. "The break row's ×3.3 applies to `a_max`; its `j_max`
  is under the same caps" is the plan's own text (line 1232), so the break multiplying `a_max` but
  not `j_max` is per plan, not a deviation at all.
- **Checks all pass** (run independently in this review, not just taken from the implementer's
  report): `ruff format --check src tests tools`, `ruff check src tests tools`, `mypy src`, `mypy
  --strict tools/replay_one_law.py`, `luac5.1 -p` on every `dcs-export` Lua file including the new
  ones and the toy plant — all clean. Full suite (`pytest tests -q -m "not slow"`, broader than
  `fast-tests.sh`'s targeted subset): **1995 passed, 5 xfailed** (3 new strict xfails from this
  stage — `test_o1_...`, and 2 parametrized instances of `test_o5_a_stronger_true_stick_...` — plus
  2 pre-existing xfails from other files). No regressions.
- **Existing tests changed, not rewritten.** `test_flight_signals_lua.py::test_control_positions_
  are_shifted_by_their_own_lag` now sets its own lags rather than reading the profile's (still
  testing the shift it names); `test_replay_one_law_tool.py::test_matrix_cells_follow_speed_and_
  bound_the_load` now asserts 1.13's superseded lift cell (6.5 + cosines) instead of 5.5. Both are
  genuine supersessions the plan itself calls out (1.13's "superseded" lines); neither is a
  rewrite that would need escalation under root `CLAUDE.md`'s Escalation Rules, and neither drops
  coverage — each still asserts the behaviour it originally asserted, against the new number.
- **body-layer untouched** except `ROADMAP/BL-B154.md` (docs); no code there.
- **Co-moving Fields.** The one new stored value (the yaw-rate hand-back count) is built in
  `init_at_take` only and travels with `fc_law` at every clear, per the table; `x_c` (lagged
  collective) likewise starts at the measured collective at the one construction site.

### Required Fixes

None. No defect in the built code was found that blocks this handoff.

### Optional Refinements

- **U66's "unable" line: the plan does not name a stage for it, and this review does not read
  Stage 1 as the stage that owes it.** The Implementation Plan's "order inside Stage 1" ((a)
  through (g)) never mentions `fc_law_kind`/`schema/flight_control.py`/the "unable" speech line;
  the only place the work is named is the "Affected Modules / Files" note ("only if U66 is
  accepted... Removed again in Stage 7"), which is scoped to the plan's whole lifetime, not a
  stage. Stage 1 also never reached card (g) — the stage stopped at the bench gate — so there is
  no live sortie yet where a speed command under 100 km/h on `law=one` would go unrefused. That
  said: **extending `test_to_api_dict_carries_every_field` (not rewriting it) does not need the
  user's permission under root `CLAUDE.md`'s own Escalation Rules** — the escalation trigger named
  there is "existing tests must be **rewritten**," and adding a field to a dict and widening a
  carries-every-field test is an extension, not a rewrite. The implementer's "not changed without
  permission" framing in `implementation-stage1.md`'s Deviations section is more cautious than the
  rule requires. This costs nothing today (nothing flies that depends on it), but before Stage 1's
  own card is flown (where a speed goal under 100 while on `law=one` first becomes reachable in
  practice) this item should move from "open item" to a named stage — Stage 1's resumption once
  (o1)/(o5) are answered is the natural place, since that is also when card (g) would fly.
- **The plan's own test-list gap, already self-disclosed.** `implementation-stage1.md` notes "the
  plan's test list named neither" for the two existing tests it changed. This is honestly
  surfaced and costs nothing here, but is worth folding into the plan text itself (1.13's
  "superseded" lines already justify both changes) so a later reader does not have to reconstruct
  the justification from the implementation note alone.
- **The generator-overshoot finding** (no closed loop yet shown not to overshoot a 90° break
  reference) and **the limit cycle at the rotor line** (P3 after recovery, toy-only) are both
  correctly flagged by the implementer as information for the architect/user before Stage 2, not
  Stage 1 defects — no action needed in this review.

### Verdict

APPROVED

### Review Confidence

Full read of `flight_law_one.lua` end to end, the `flight_control.lua`/`flight_desired.lua`/
`Export.lua` diffs in full, the relevant plan sections (7, 1.13, Co-moving Fields, Affected
Modules/Implementation Plan, U66's decision text), `implementation-stage1.md` and `alignment.md`'s
Stage-1-relevant rows. Checks (`ruff format`/`ruff check`/`mypy`/`luac5.1 -p`/full pytest run) run
independently in this review rather than taken on the implementer's report alone. Test files
(`test_flight_law_one_lua.py`, `test_flight_control_one_law_seam.py`, `test_flight_desired_lua.py`)
spot-checked for the xfail count and digest-test shape rather than read line by line; the toy plant
(`one_law_toy.lua`) and the bench numbers in "The bench gate and the bench cases" were read as
reported, not independently re-derived (the implementer's own numbers are internally consistent
and match 1.13's measured figures, and re-deriving the toy's physics was judged lower value than
the checks above for this pass).
