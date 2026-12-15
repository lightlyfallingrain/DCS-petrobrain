# Review: BL-B154 amendment 8 (plan 1.18, U87 = A)

DCS World video game add-on: this review covers Lua/Python code that flies the simulated Mi-24P
for Petrovich's AI copilot in DCS World. Nothing here controls real hardware.

Branch `feature/bl-b154-one-law`, build `e60a19b0..01a270cd` (four commits), tip
`01a270cdc1efd32f2a2f91241ba7cc0dc7f81393`, fast-forwarded into this worktree cleanly
(`git status --porcelain` empty throughout).

## Scope read

- `plans/flight-law-one-law/plan.md` section 1.18 (1)-(7), D8-1 to D8-4, U87 (Part 2, Decisions
  Requiring User Input).
- `plans/flight-law-one-law/implementation-stage1.md`, "Amendment 8 build".
- `plans/flight-law-one-law/alignment.md`, amendment 8 sections (plan-aligner already traced
  ALIGNED on both the per-amendment and the whole-plan check; U87 correctly carried open before
  the user answered it, "A" recorded in the plan's Implementation Plan and Part 2).
- `plans/flight-law-one-law/review-stage1-amendment7.md` (format/calibration reference).
- Agent memory: `plan-aligner/project_bl_b154_amendment8_sideslip_function_of_speed.md` and
  `architect/feedback_replay_the_rule_over_flown_traces_before_adding_mechanism.md` — nothing in
  the code read below contradicts either.

## Claim-by-claim verification (code read, not the implementer's account)

- **`M.beta_rest_fn`** (`flight_law_one.lua:+829..+843`). `not finite(ias_kmh) -> nil`; otherwise
  `v = clamp(ias_kmh, beta_rest_v_lo_kmh, beta_rest_v_hi_kmh)`, `beta = beta_rest_a / (v*v) +
  beta_rest_b`, and a non-finite result also returns `nil`. `flight_profile.lua`: `beta_rest_a =
  256000.0`, `beta_rest_b = -4.3`, `beta_rest_v_lo_kmh = 150.0`, `beta_rest_v_hi_kmh = 320.0` —
  matches 256000/V² − 4.3 clamped to 150–320 exactly. `test_at_the_function_of_speed_and_its_bounds`
  confirms 7.08°/2.10°/−0.20° at 150/200/250 km/h and holds at the boundary values for 0, negative,
  1e9 km/h and `nil`/NaN/±inf. In `step_steered`, when `fn == nil` (missing/non-finite speed)
  `nx.beta_fn` is simply never reassigned — the caller holds the last value, as claimed.
- **`beta_rest = beta_fn + beta_trim`, written every step.** `step_steered` sets
  `nx.beta_rest = nx.beta_fn + nx.beta_trim` before the fade/offset logic that reads it (the line
  ordering matters and is correct); `init_at_take` likewise sets `beta_rest = beta_fn + beta_trim`
  before putting it in the returned state. Confirmed by test: `beta_rest` minus
  `(beta_fn + beta_trim)` is asserted exactly 0 on every step of every (au)/(av)/(aw) run
  (`sum_off` in the `rest8` harness), and the trace test
  (`test_the_wanted_rates_are_traced_every_step`) checks `ol_beta_trim` against the known
  150/200 km/h values to four decimals.
- **The trim gate: unchanged, now `M.beta_at_rest`.** The new function
  (`flight_law_one.lua:+849..+855`) reproduces the three checks the inline code had before (nose
  turn rate under `turn_settle_deg_s`, ball within `beta_rest_ball`, bank under
  `takeover_level_bank_deg`) verbatim — confirmed by diffing the removed inline block against the
  new function body line by line. The fourth condition, "the heading plan at rest"
  (`math.abs(nx.ref_hdg.v) < profile.turn_settle_deg_s`), is correctly kept outside
  `M.beta_at_rest` and re-added at the one call site in `step_steered` that needs it — `M.beta_at_rest`
  is also called, without that fourth condition, from `init_at_take`'s D8-3 take logic, which is
  right: a take has no running heading plan to be at rest yet.
- **Re-anchoring.** `step_steered`: `if fn ~= nil then if not nx.beta_fn_ok then nx.beta_trim =
  nx.beta_trim - (fn - nx.beta_fn); nx.beta_fn_ok = true end; nx.beta_fn = fn end`. Worked by hand:
  at a take with no speed, `beta_fn` is seeded 0.0 and `beta_fn_ok` false; on the first good speed,
  `beta_trim_new = beta_trim_old - (fn - 0) = beta_trim_old - fn`, then `beta_fn = fn`, so
  `beta_rest_new = fn + (beta_trim_old - fn) = beta_trim_old = beta_rest_old` — the sum does not
  step, exactly as claimed. `beta_fn_ok` only ever flips false→true once, so this fires only on
  the first good speed after a take made without one, never again. Matches
  `test_at_a_take_without_a_speed_measures_and_the_first_speed_steps_nothing`.
- **D8-3 at a take** (`init_at_take:+1054..+1072`). With `beta_fn_ok` false (no good speed) or
  `M.beta_at_rest(inp, profile, limits)` true: `beta_trim = beta - beta_fn` (the take measures).
  Otherwise (ball out, good speed): `beta_trim` stays its initialized `0.0`, and
  `beta_off = beta - (beta_fn + beta_trim) = beta - beta_fn`, which is exactly D8-3's stated
  `ref_hdg.x = psi + beta - beta_rest` with `beta_rest = beta_fn` (trim 0) — the heading reference
  starts at the steered heading, no control moves on the take's step, and the goal (unchanged
  code, not touched by this diff) stays the nose's heading. With `inp.beta == nil`: the `if
  inp.beta ~= nil` block is skipped entirely, so `beta_trim` and `beta_off` both stay `0.0` and
  `beta_rest = beta_fn` — "the function alone" is literally what the state holds. All four take
  shapes in the task's checklist match the code exactly, and each is covered by a (aw)/(at) test
  that asserts the derived value, not just that the code ran.
- **Trace and tools.** New field `ol_beta_trim` is appended last in `trace_fields`'s format string
  and `n(state.beta_trim)` argument list — confirmed in the diff and by
  `test_the_wanted_rates_are_traced_every_step`. `replay_one_law.py` gains
  `nose_off_reference`/`roll_outs` additions to `rest_report`/`change_report`, and a `holds`-keyed
  per-hold trim mean/range in `rest_report`, both exercised by
  `test_the_nose_against_the_heading_reference_after_a_roll_out` and
  `test_the_trim_is_read_per_hold`. Four new profile values confirmed in `flight_profile.lua`
  (`beta_rest_a/b/v_lo_kmh/v_hi_kmh`). `debug_api.lua` has **zero diff** in this four-commit range
  (confirmed by `git diff e60a19b0 01a270cd -- .../debug_api.lua` returning nothing) and
  `ONE_LAW_KEYS` still has exactly 20 entries with none of the four new constants in it — "no new
  in-flight key" is literally true, not merely claimed.
- **Version and today's law.** `Export.lua`'s `EXPORT_SCRIPT_VERSION` and
  `collector/server.py`'s `EXPECTED_EXPORT_VERSION` are both bumped to `"2026-12-06b"`
  (confirmed by reading both files directly), with the comment above each correctly naming the two
  modules changed and "no wire field changes". `flight_control.lua`/`flight_desired.lua` do not
  appear in `git diff --name-only e60a19b0 01a270cd`, and
  `test_flight_control_one_law_seam.py`'s pinned digest passes (confirmed in the fast-tests run
  below) — today's law is untouched.
- **Edited tests.** All four direct `st.beta_rest` writer sites checked: `rest7`'s
  `start_rest ~= nil` branch now also sets `st.beta_trim = start_rest - st.beta_fn` before setting
  `st.beta_rest = start_rest` (so the write survives the next recompute);
  `test_a_lost_sideslip_is_held_then_faded_never_read_as_none` and
  `test_the_in_band_flag_reads_the_nose_not_the_steered_heading` both now set
  `st.beta_rest = st.beta_fn + st.beta_trim` instead of a bare literal;
  `test_aq_the_sideslip_at_rest_never_moves_while_the_gate_is_shut` now sets `st.beta_trim = 2.0 -
  st.beta_fn` and asserts the *sum's movement* is `0.0` rather than the sum itself `== 2.0` (needed
  because `2 - fn + fn` is not bit-exact `2.0` in floating point — a legitimate, not a loosened,
  change: the shut-gate property being tested, "does not move", is preserved exactly). The rename
  `test_a_take_starts_the_sideslip_at_rest_at_the_sideslip` → `test_a_take_at_rest_starts_…` is a
  rename only — its assertions are byte-identical in the diff. The test not in the plan's own
  list, `test_a_take_without_a_sideslip_steers_the_nose_and_a_reading_joins_gradually`, is called
  out explicitly by the implementer as a deviation and is handled correctly: it now asserts
  `beta_trim == 0`, `beta_rest == beta_fn`, matching Co-moving Fields' own stated rule for this
  case, with its gradual-join assertions otherwise unchanged. None of the seven edits weakens what
  is actually checked; several (the three direct writers, the gate-shut test) make the assertion
  *more* specific than before (comparing against the derived two-term value rather than a bare
  literal).
- **(au) wording vs. test.** The plan text (1.18 (6)) says "more than 5° past" for the turn
  counterfactual; the built test's docstring explains plainly why that cannot hold for both turn
  directions — the stale ~7° value "puts the nose right of the goal whichever way the turn went,
  so it is 6.51° past after the right turn and 7.09° short after the left" — and the assertion
  reads `_f(off, "worst") > 5.0`, where `worst` is `math.max(worst, math.abs(e))`, i.e. a magnitude,
  not a signed "past" value. This is an honest correction, not a quiet loosening: the docstring
  states the actual flown numbers and the reason for the change in the same breath the plan's
  wording is deviated from, exactly as `implementation-stage1.md`'s own "Deviations from the plan's
  wording" section discloses it. The deviation only changes *what word* describes the direction,
  not the 5° threshold itself or which cases are checked.
- **The vacuous test, `rest7`'s `st.beta_rest = start`.** Confirmed as described: before the fix,
  setting only `st.beta_rest` (not `st.beta_trim`) in the harness callback was silently overwritten
  on the very next `step_steered` call by `nx.beta_rest = nx.beta_fn + nx.beta_trim`, so the
  intended starting condition never actually took effect, and the test still passed because
  nothing was checking the pre-recompute value. The implementer's own account of finding this (via
  the `a, b = 0` counterfactual run, where this writer alone did not go red while the other three
  did) is corroborated by the diff: the fix adds the missing `st.beta_trim = start_rest -
  st.beta_fn` line immediately before the now-effective `st.beta_rest = start_rest`.
- **Smoke replay of card 6.** `test_the_nose_against_the_heading_reference_after_a_roll_out` and
  `test_the_trim_is_read_per_hold` reproduce 8.5°/14.5s-style synthetic numbers against a
  constructed trace, not card 6 itself directly in the test file — but `implementation-stage1.md`'s
  own "Replay over card 6's trace as flown (smoke, (f))" states 9.27° (31.6 s) for row 1 and 8.46°
  (34.3 s) for row 4, inside its stated go band (8°–10°) — this is a replay-tool run over the real
  flown trace, not a unit test assertion, and is reported as "smoke", matching its own description
  rather than being passed off as a go/no-go test result.

## Plan conformance

D8-1 through D8-4 are built exactly as specified in 1.18 (3), including the one piece the plan
flags as *not yet decided when the amendment was written* — D8-3's three-way choice — which is
built as option (a), matching U87's recorded answer ("A") and the plan's own "this is what the
plan builds unless the user answers otherwise." No scope beyond 1.18 is touched: `debug_api.lua`,
`flight_control.lua`, `flight_desired.lua` are all absent from the diff, and the collective/floor/
ground-avoidance/control-left mechanisms are untouched (confirmed by `alignment.md`'s own grep for
`a_need`/`a_lo`/`left_i`, independently spot-checked here by grepping the diff itself for the same
three names — no hits). The `bench/candidate-amendment8.diff`'s `beta_take_mode` switch and its
"nil when a and b are both 0" idea are correctly *not* built — the implementer states the simpler
reading (0 at every speed is already what the formula gives) and that is what the code does.

## Sane values, always

`beta_fn` cannot leave its stated −1.80° to +7.08° window (a plain clamp on `V` before the
division, never a stand-in speed), and is checked with `math.isfinite()`-equivalent (`finite()`,
the same helper `lift_per_vs` uses) at both the input and the computed result — covering the one
case worth double-checking for a function with `V` in a denominator: `V` is clamped to 150–320
*before* `v*v` is computed, so division by zero or a near-zero `v` cannot occur, and the plan's own
"inferred, not shown" physics derivation is not laundered as fact (the profile comment and
`alignment.md` both call it "inferred"). `beta_trim` has no bound of its own (consistent with
D7-1 and the user's standing direction against a fixed limit), but its derived bound — input `beta`
clamped to ±20°, `beta_fn` bounded to [−1.80°, +7.08°] — gives `beta_trim` a worst case of
−27.08° to +21.8°, inside the stated "cannot leave ±27.1°" (a correct, if slightly loose on the
positive side, magnitude bound; not a defect). This is a routine-flying mechanism, not a
protective one, and the plan/alignment check's own grep for `a_need`/`a_lo`/`left_i` (repeated
independently here) confirms it never reaches a protective or ground-avoidance line.

## Couplings (as named in the build note, checked)

- `beta_rest_a`/`beta_rest_b` change together (one fit); with `beta_rest_v_lo_kmh`/`_hi_kmh` they
  fix the function's range, which in turn bounds the trim together with `beta_max_deg` — confirmed
  above, no code enforces this as an assertion, consistent with "not guarded" and with the fact
  that none of these four values is an in-flight key (so cannot be changed one at a time while
  flying).
- `M.beta_at_rest` is now shared by the trim's gate (`step_steered`, plus the heading-plan-at-rest
  check kept separate there) and the D8-3 take (`init_at_take`, without that extra check) — both
  call sites confirmed in the diff; `turn_settle_deg_s`, `beta_rest_ball`, `takeover_level_bank_deg`
  move both together, as stated.
- A ball-out take's bank is the ordinary heading plan's own, bounded by `max_turn_bank_deg` —
  confirmed: D8-3 sets no bank of its own, only `ref_hdg.x`/`beta_off`/`beta_trim`; the bank that
  follows is whatever the existing heading-plan/bank-lead machinery produces for that heading
  error, unchanged by this diff.
- The toy's `YAW_FIT` rests (2.0°/2.0°/0.0°) differ from the function's values (7.08°/2.10°/−0.20°)
  — confirmed as the documented reason three bench/test cases moved slightly (`test_aa_…[200-90.0]`,
  `test_aa_a_sideslip_dropping_out_mid_turn_steps_nothing[250-±90.0]`), both within the stated go
  bounds.

## Checks (aircraft-layer, run directly, not reused from the implementer's report)

- `ruff format --check src tests tools`: pass (103 files already formatted).
- `ruff check src tests tools`: pass, no findings.
- `cd aircraft-layer && .venv/bin/mypy src` (strict, run from inside the subproject): pass, 31
  source files.
- `.venv/bin/mypy --strict tools/replay_one_law.py`: pass.
- `luac5.1 -p` on `Export.lua`, `flight_law_one.lua`, `flight_profile.lua`,
  `tests/one_law_toy.lua`: all pass.
- `.claude/scripts/fast-tests.sh aircraft-layer`: **2004 passed, 9 xfailed** — matches the
  implementer's reported count exactly.
- `pytest tests/test_flight_control_one_law_seam.py tests/test_export_lua_constants_parity.py -q`:
  **15 passed** — matches.

(`aircraft-layer/.venv` was a missing symlink to the main checkout's venv for the duration of this
review; removed afterward, never staged.)

## Pruned comments

Three blocks checked against the diff: the take's steered-heading comment and `step_steered`'s
header in `flight_law_one.lua`, and the steered-heading block in `flight_profile.lua`. All three
are rewritten, not merely appended to, and in each case the dated/measured content survives
verbatim — `flight_profile.lua`'s block still carries "D7-1: it rests at 7.3 deg at 150 km/h, 1.7
at 200, 0 at 250; the old 3 deg, from the measured +1.9 to +2.0 deg at 200 km/h and -0.5 to 0 at
250, held the nose 4 deg short at 150" unchanged, with the new fit's own dated measurement (68
holds, 0.21° rms, 0.60° max, 2026-12-06) added beside it rather than replacing it. `trace_fields`'s
header comment is extended to name `ol_spd_trail` (amendment 7, previously missing from the list)
alongside the new `ol_beta_trim` — a genuine gap-fix, not scope creep.

## Findings

None blocking, and nothing optional worth flagging beyond what the implementer's own "Notable
Discoveries" section already states (the vacuous-test finding, the (au) short-vs-past
counterfactual). Both were independently re-derived above rather than taken on trust, and both
hold up.

### Verdict

APPROVED

### Review Confidence

Full read. Every claim in the review task was re-derived from the diff/live files directly (not
from the implementer's or plan-aligner's account), all four required checks were run fresh in this
worktree, and the test edits were read line by line rather than sampled.
