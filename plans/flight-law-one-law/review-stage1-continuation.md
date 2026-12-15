# Review: BL-B154 Stage 1 continuation (plan amendment 4)

Video game add-on context: Petrobrain is a hobby add-on for the DCS World flight-simulation video
game; the "law" is the Lua that flies the simulated Mi-24P for the player's AI copilot. Nothing
here controls real hardware.

**Branch:** `feature/bl-b154-one-law`, tip `de21c267`. HEAD was a strict ancestor (`22c25dd3`,
clean tree); fast-forwarded with `git merge --ff-only de21c267`. **Scope:** the single commit
`fcac7b6e..de21c267` ("BL-B154 Stage 1 continuation: plan amendment 4, every reference looks
ahead").

### Review Summary

Checked the commit against `plans/flight-law-one-law/plan.md` section 1.14 (amendment 4) and its
2026-12-05 "look ahead, not follow behind" extension, `implementation-stage1.md`'s "Stage 1
continuation" section, `alignment.md`'s amendment-4 and whole-plan checks, root `CLAUDE.md` ("Sane
values, always"), and `aircraft-layer/CLAUDE.md`.

**The five reported bench failures are each exactly what the implementer's report says.** Read
the test code and reasons directly:

1. **(t), the stick at 1.5 /s (0.093 vs 0.10–0.20):** a genuine consequence of the flown pitch
   gain (measured in flight, not chosen for this bench case) — the gain trades stick gentleness
   for nose speed. Not a defect in this commit's own work; not previously in 1.14's list of
   re-based cases either, so correctly flagged as a new gap rather than silently folded into the
   "re-based" set. Correctly a strict xfail, untuned, for the user.
2–4. **(aa) wanted-bank-step cases (3.80° at 150 km/h/90°, 7.06° at 200 km/h slower nose, up to
   5.21° with sideslip missing from the take):** each number matches the plan's own bench table in
   1.14 ("D4-1 and D4-2" column, "A slower nose" row, "D4-1 alone" column respectively) almost
   exactly. These are criteria the plan itself wrote beside bench numbers that already broke them
   — confirmed by reading 1.14's own tables, not just trusting the implementer's claim. Correctly
   xfailed, not silently loosened or hidden.
5. **(ac), no toy setting matches the flight's 1.3 Hz circle:** matches the plan's own account in
   1.14 ("the loop in the air has more gain or more delay than the toy's... It is not known
   which") — a known, disclosed toy limitation, not a code defect. Correctly recorded, not forced
   to pass by loosening the toy.

None of the five is a plan amendment the implementer silently skipped; all five are either a toy
limitation or a plan criterion that the plan's own numbers already contradicted, and each is
disclosed with numbers in `implementation-stage1.md` rather than hidden.

**Mechanism checks, read against the code (not just the implementation note):**

- **D4-1 formula**, all three references: `wait_factor`/`ahead_of` compute a one-sided scale from
  the reference's *own* rate/value against the measured value, and `advance_reference`/
  `step_wanted` multiply the reference's own rate by `wait` — never assign `ref.x`/`ref.v`/`ref.a`
  from a measurement. The deleted `lead_bound_value`/`lead_bound_rate` (which did copy the
  measured rate) are gone, confirmed in the diff. Matches the plan's formulas verbatim for heading,
  speed and height (`psi_dot* = v_ref × wait + k_psi × (...)`, `a_f* = v_ref(speed) × wait + k_v ×
  (...)`, `a_u* = a_ref(height) × wait + k_w × (...) + k_h × (...)`).
- **D4-2's steered heading is air-relative, never ground track**: `psi_s = psi + beta_off`
  (`beta_off = beta − beta_rest`), used only in the heading reference's `ahead_of`/error term and
  in `step_wanted`'s `psi_dot_star` correction. Everything else — `in_band_heading`, the readback
  (implicit via `heading_goal_deg`/`inp.psi`), `yaw_damping` — reads `inp.psi` (the nose) or rate
  fields, confirmed by grep across the file. No ground-track quantity is read anywhere in this
  module.
- **Missing/non-finite sideslip degrades without a step**: `step_steered` holds the last offset for
  `beta_hold_s` (no change on the first missing frame), then calls `approach()` toward zero at
  `beta_fade_deg_s`/s — a ramp, not an assignment. A later good reading rejoins via the same
  `approach()` path. Confirmed by code and by the dedicated toy/test coverage (`test_aa_without_a
  _sideslip_the_law_steers_the_nose`, `test_aa_a_sideslip_dropping_out_mid_turn_steps_nothing`,
  the D4-2 unit tests).
- **No reference copies the measured rate after the take** (all three): verified above; the only
  place a measurement sets reference state is `init_at_take`'s one-time `beta_rest`/`beta_off`
  seed, which is the take itself, not a later step.
- **Every new constant names its source**: checked `flight_profile.lua`'s diff directly —
  `k_rate_pitch`, `gen_end_share`, `lead_wait_from`, `beta_max_deg`, `beta_rest_max_deg`,
  `beta_rest_tau_s`, `beta_hold_s`, `beta_fade_deg_s`, `rho_d_scale`, `k_ball_pedal` each carry a
  flight measurement, a bench reading, or an explicit "first cut" with a range. None is a bare
  number with no provenance.
- **`one_law__NAME` debug keys are flag-gated, whitelisted and bounded**: `debug_api.lua`'s
  `ONE_LAW_KEYS` (10 names, matching the implementation note's list exactly) is the only route in
  (`profile_slot` resolves `one_law__X` to `profile.one_law.X`; any other `one_law__` name or any
  name not in the table is refused before any write); each set is range-checked and finite-checked
  before being applied; `reset`/`on_stop` restore via the same `profile_slot` resolution. A
  dedicated test (`test_every_one_law_key_names_a_profile_number_inside_its_bounds`) proves every
  shipped value sits inside its own debug-aid bound, so `reset` cannot return to an out-of-bound
  value — the mutation case this project has been burned by before.
- **`EXPORT_SCRIPT_VERSION`/`EXPECTED_EXPORT_VERSION`**: both bumped to `2026-12-05` with matching
  comments (`Export.lua`, `collector/server.py`), each explaining the same reason (no wire change,
  but deployed modules changed). Consistent.
- **`read_measured`'s new `sideslip_deg`/`sideslip_valid`**: sourced from
  `LoGetAngleOfSideSlip` through `law_is_finite`, non-finite coerced to `nil` — checked with
  `math.isfinite` (via `law_is_finite`) at the parse, per the standing float rule.
- **Sane values**: the floor's new `a_lo` bound only narrows the existing downward clamp (never
  relaxes the aircraft-limit clamp that wraps it); `wait_factor`/`advance_reference` are both
  `finite()`-guarded against non-finite/zero-division inputs and degrade to safe defaults (`wait=1`,
  "moves nothing"). No new unguarded division or unbounded ratio found in the diff.

**Checks run** (aircraft-layer, body-layer): `ruff format --check`, `ruff check`, `mypy src`
(strict), `mypy --strict tools/replay_one_law.py` — all clean. Touched Lua tests
(`test_flight_law_one_lua.py`, `test_debug_api_lua.py`, `test_replay_one_law_tool.py`,
`test_flight_control_one_law_seam.py`, `test_flight_desired_lua.py`, `test_flight_signals_lua.py`,
`test_flight_step_aid_lua.py`): 307 passed, 7 xfailed. `body-layer/tests/test_flight_test_tool.py`:
12 passed. Full `not slow` suites: aircraft-layer 2106 passed / 9 xfailed; body-layer (`-n auto`)
3971 passed / 4 xfailed ("background brain reply poll failed (retrying)" lines are expected
unrelated log noise from an unconfigured brain endpoint, not test failures). No unexpected
failures anywhere.

### Required Fixes

None.

### Optional Refinements

- `implementation-stage1.md` already names the right next step itself ("Items 2 to 4 are criteria
  the plan wrote beside bench numbers that already broke them") — consider folding that
  observation into 1.14's own bench table in `plan.md` (a one-line annotation on the affected
  rows) so a future reader of the plan alone, not the implementation note, sees the criteria were
  already known to be optimistic. Cosmetic; does not block the card.
- `reference_report` in `replay_one_law.py` is untested against a real flight trace (only the
  synthetic one in `test_replay_one_law_tool.py`); low risk, since the formulas mirror
  already-tested trace-field names, and the tool is explicitly outside pipeline code.

### Verdict

**APPROVED.**

### Review Confidence

Full read. Read `plan.md` section 1.14 and the "look ahead" extension in full, `alignment.md`'s
amendment-4 and whole-plan checks, `implementation-stage1.md`'s continuation section in full, the
entire commit diff (`fcac7b6e..de21c267`, 18 files), and the relevant test files for all five
reported xfails plus the debug-API bounds test. Ran every format/lint/type/test command named in
the task, including both subprojects' full `not slow` suites, not only the touched-test subset.
