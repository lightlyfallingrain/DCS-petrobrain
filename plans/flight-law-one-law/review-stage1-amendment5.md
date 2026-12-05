# Review: BL-B154 Stage 1, amendment 5 build

Video game add-on context: Petrobrain is a hobby add-on for the DCS World flight-simulation video
game; the "law" is the Lua that flies the simulated Mi-24P for the player's AI copilot. Nothing
here controls real hardware.

**Branch:** `feature/bl-b154-one-law`, tip `398bb2fc`. HEAD (`22c25dd3`) was a strict ancestor,
clean tree; fast-forwarded with `git merge --ff-only 398bb2fc`. **Scope:** `2a053b87..398bb2fc`
(five commits: the amendment 5 build, the replay-tool change report, the export version bump, the
(ai) xfail-reason fix, and the implementation-note/roadmap/CLAUDE.md/memory commit). Diff checked
against the previous build with `git diff ac0b4703 398bb2fc`.

### Review Summary

Checked against `plans/flight-law-one-law/plan.md` section 1.15 (1)-(7), Diagram 9, tests
(ad)-(ai), U79/U80; `implementation-stage1.md`'s "Amendment 5 build" section; the prior review
(`review-stage1-continuation.md`); and `alignment.md`'s amendment 5 sections (Finding 1: U80
answered but not wired into any build step).

**U80's wiring (Finding 1) is now built, not just claimed.** 1.15 (7) is a documented main-loop
addition to the plan itself (added 2026-12-05 "after the plan check found it unwired"), and the
code matches it exactly:
- `flight_law_one.lua`'s `speed_row` reads `profile.one_law.speed_accel_cap_mps2` (now 0.8), not
  the shared `profile.speed_accel_cap_mps2`.
- `flight_control.lua` (today's law) still reads the shared `profile.speed_accel_cap_mps2`
  (unchanged at 1.4) — grepped directly, not inferred from the implementer's note.
- `flight_profile.lua`'s `one_law` block carries its own `speed_accel_cap_mps2 = 0.8` with a
  comment that names the toy table it was chosen from (1.4/1.0/0.9/0.8/0.7 → wanted/nose/time),
  and the shared value at module top is untouched.
- `debug_api.lua`'s `ONE_LAW_KEYS` carries `speed_accel_cap_mps2 = {0.5, 1.4}` — bounded at
  today's own value, so the debug aid cannot push the one law's cap above what today's law uses.
- `test_u80_a_speed_up_to_250_never_puts_the_nose_more_than_10_deg_down` asserts the shipped cap
  keeps both the wanted and flown nose at or above −10°, that the 1.4 case violates it (so the
  test would fail without U80's change), and that today's shared value is untouched at 1.4.
This closes the plan-aligner's Finding 1 in code, not only in the plan's own text.

**Today's law has no behaviour change**, as claimed: `flight_control.lua` and `flight_desired.lua`
are absent from the diff entirely (`git diff ac0b4703 398bb2fc --stat` touches only
`flight_law_one.lua`, `flight_profile.lua`, `debug_api.lua`, `Export.lua` (version string),
`collector/server.py` (version string), the toy, and tests/tools).

**D5-1 through D5-4, read against the code, not just the note:**
- `M.turn_pedal` (D5-1): returns `nil` (term holds, via `nx = copy(state)` carrying `turn_ped`
  forward) without a finite `phi`/`v_t`/`ias_kmh`; a missing `phi_dot_star` degrades to `0.0`
  rather than propagating `nil` into the turn term. At a take (`init_at_take`), it is seeded with
  the roll rate forced to `0.0`, so a take in a bank moves no pedal for it, matching the plan and
  the implementer's claim. `step_pedal_pre` moves the stored position toward the target at
  `pedal_rate_max * dt` (a rate-limited approach, not an assignment) — the "position, only its
  change moves the pedals" property holds in code.
- `M.bank_lead` (D5-2): all five inputs (`a_ref`, `wait`, `share`, `phi`, `v_t`, plus the cfg
  scale) are `finite()`-gated, defaulting to `0.0` (no lead) rather than NaN/garbage propagating.
  `lead * phi > 0.0` zeros the lead toward more bank, matching "only toward less bank." The result
  is added inside `wanted_turning`'s existing `roll_rate_max_deg_s`/`roll_accel_max_deg_s2`
  clamps — it cannot move the roll command faster than the pre-existing bound allows.
- D5-3 (`step_steered`): the "at rest" gate now requires `inp.psi_dot` and `inp.ball` both
  present and finite in addition to the heading reference and bank conditions; a missing rate or
  ball is correctly treated as "not at rest" (the sideslip offset holds, never silently assumed
  level).
- D5-4: `rho_d_table` 200/250 km/h changed to 0.40/0.50 in `flight_profile.lua`, matching the
  fitted/steady-turn numbers in the plan's own table.

**The (ad) 40° xfail and the follow-behind finding are each exactly what the report says.**
Read the xfail reason and the counterfactual test directly: at 250 km/h, 90° left, 40° limit, the
bank reaches 41.26° (1.26° past a 1° allowance); the law of 1.14 on the same case already read
41.04° before this amendment, and the added right pedal from D5-4 pushes the rest through the
toy's pedal-to-bank cross term because the expected-pedal-with-collective term is applied after
the solve, outside the roll row's view — this matches the newly-named follow-behind item ("the
expected pedal with the collective is applied after the solve, so the roll row never sees it") in
`implementation-stage1.md`. Every other case in the same parametrized sweep is within 1° (30° limit
cases within 0.90°). This is a disclosed, small (just over the plan's 1° allowance, well inside
the aircraft's own abnormal-attitude threshold of 60° bank, U71), untuned residual — not a sane-
values violation, and correctly a strict xfail rather than loosened or silently accepted.

**D5-5 (lift-row finding) and D5-6 (not built) match the report.** `test_ag_the_lift_row_delivers_
what_it_asks_on_the_toy` shows the toy itself delivers 0.965-0.991 of what it asks (so card 1's
0.74 is not the law's own arithmetic — nothing changed in the law, as claimed).
`test_ai_the_toy_nods_the_nose_twice_as_card_1_did` is a strict xfail with the gate's own numbers
("the toy ... does not nod the nose ... D5-6 is not built on a guess ... it comes back with these
numbers") — read directly, matches 1.15 (4)'s stated stop condition ("If the toy cannot be made to
show it, D5-6 is not built on a guess"). This is the plan's own named stop condition, not a miss.

**Debug-key whitelist and bounds:** `ONE_LAW_KEYS` now has 15 entries (10 existing + the 5 new:
`turn_ped_scale`, `turn_ped_lead_s`, `bank_lead_share`, `beta_rest_ball`, `speed_accel_cap_mps2`),
each with an explicit range. `profile_slot` resolves `one_law__NAME` only through this table;
`M.handle_profile_command` refuses any key not in it, refuses non-finite or out-of-range values
before writing, and `restore_profile`/`on_stop` write back the pre-set original through the same
`profile_slot` resolution — so a reset cannot land on an out-of-bound value.
`test_every_one_law_key_names_a_profile_number_inside_its_bounds` asserts exactly 15 keys and that
every shipped default sits inside its own bound.

**Test edits: forced, not loosened.** All three named edits were checked directly against the
diff:
- `rho_d` at 250 km/h: `-0.23 * 0.01` → `-0.50 * 0.01` — a direct consequence of D5-4's table
  change, with a comment naming the amendment and the old value.
- `rho_d_scale` 1.5 test switched from 250 km/h to 150 km/h, because at 250/200 km/h the new
  0.50/0.40 table values now exceed `expect_share` (the clamp), so the old assertion no longer
  exercises what it was meant to; the new assertion is tighter, not weaker (it reads the value at
  a speed where the clamp doesn't interfere, and still asserts the same `rho_d_scale` relationship).
- `test_every_one_law_key_names_a_profile_number_inside_its_bounds`: 10 → 15 — a strictly larger
  assertion (more keys checked), not a reduction.
No existing bound, tolerance, or go-criterion was widened anywhere in the diff.

**`EXPORT_SCRIPT_VERSION`/`EXPECTED_EXPORT_VERSION`**: both bumped to `"2026-12-05b"` with matching
comments on both sides (`Export.lua`, `collector/server.py`), each naming what changed and that
there is no wire-field change. Consistent.

**Sane values:** every new function (`turn_pedal`, `bank_lead`) is `finite()`-gated on every
input and degrades to a safe default (hold / zero), never propagating NaN/inf, and the results are
clamped within the pre-existing attitude-rate bounds (`roll_rate_max_deg_s`/`roll_accel_max_deg_s2`
for the lead; `turn_ped_max` plus the pedals' own `pedal_rate_max` for the turn pedal). `beta_rest_
ball`'s new gate correctly treats a missing turn rate or ball as "not at rest" rather than
defaulting to "at rest." The one place values exceed a stated bound (the (ad) 40° bank xfail) is
disclosed with its number and is 1.26° past a 1° allowance on a 40° soft limit, nowhere near the
60° abnormal-attitude hand-back threshold — not a protective-need or aircraft-limit violation.

**Tuning-constant practice:** every new `one_law`-scoped constant (`k_turn_table`,
`turn_ped_lead_s`, `turn_ped_scale`, `turn_ped_max`, `bank_lead_share`, `beta_rest_ball`,
`speed_accel_cap_mps2`) carries a `#:`-equivalent Lua comment naming its source (a flight
measurement, a bench reading, or an explicit first cut with a range) — read directly in
`flight_profile.lua`'s diff, not taken from the implementation note. These are outside
body-layer, so (per root `CLAUDE.md`) there is no loader to route them through; the implementer's
note says so explicitly and that is correct — `aircraft-layer` has no `defaults.toml` generator to
check against. The debug-API bound table (`ONE_LAW_KEYS`) duplicates each range as the in-flight
settable bound, and the dedicated test holds every shipped default inside it.

**Comment pruning:** nothing was shortened in the changed blocks (`step_steered`,
`step_pedal_pre`, `wanted_turning`, `trace_fields`, the module header) — each was extended with the
new behaviour's own rationale, confirmed by reading the diff; no durable (dated/measured) line was
removed.

**Checks run** (aircraft-layer only; body-layer's only change is `ROADMAP/BL-B154.md`, text, no
code — confirmed by `git diff --stat`): `ruff format --check src tests tools` — 103 files already
formatted. `ruff check src tests tools` — all checks passed. `mypy src` (strict, run from inside
the subproject) — success, 31 files. `mypy --strict tools/replay_one_law.py` — success. `luac5.1
-p` on the four changed Lua files (`flight_law_one.lua`, `flight_profile.lua`, `debug_api.lua`,
`Export.lua`) — all pass. `.claude/scripts/fast-tests.sh aircraft-layer` — smoke pass, 1921 passed,
10 xfailed, matching the implementer's reported count exactly. The venv was reached via a
temporary symlink to the main checkout's `.venv`, removed before this review was committed.

### Required Fixes

None.

### Optional Refinements

- The (ad) 40° follow-behind finding ("the expected pedal with the collective is applied after
  the solve, so the roll row never sees it") is recorded in the implementation note and the xfail
  reason but not yet in the plan's own 1.15 (5) follow-behind table under a numbered row (it is
  described in prose at the end of that section). A future reader of the plan alone would need the
  implementation note to find the exact mechanism. Cosmetic; does not block the card.
- `delivery()`/`_nose_reversals()`/`change_report()` in `replay_one_law.py` are unit-tested only
  against a synthetic trace (`test_replay_one_law_tool.py`), not against card 1's real trace file
  directly in the test suite — the implementation note's "47 543 steps ... 0.74 of asked ... three
  reversals" result is reported as a manual replay run, not as an automated regression test. Low
  risk (the tool is explicitly outside pipeline code and the formulas are unit-tested), but a
  future change to `delivery()`'s fitting method would not be caught against the one real flight
  it was validated on.

### Verdict

**APPROVED.**

### Review Confidence

Full read. Read `plan.md` section 1.15 (1)-(7) and Diagram 9 in full, `alignment.md`'s amendment-5
plan check and whole-plan check in full (including Finding 1), `implementation-stage1.md`'s
"Amendment 5 build" section in full, the prior review for continuity, and the complete diff
`ac0b4703..398bb2fc` across all nine changed files (Lua and Python). Read the actual code for
`turn_pedal`, `bank_lead`, `step_steered`'s D5-3 gate, `speed_row`, the `ONE_LAW_KEYS` table and
its enforcement path, and the three edited tests, rather than relying on the implementer's prose.
Ran every format/lint/type/Lua-syntax/test command named in the task for aircraft-layer; body-layer
needed no run (text-only change, confirmed by diff).
