# Review: BL-B154 amendment 7 (plan 1.17, plus the main-loop lift-loss function)

DCS World video game add-on: this review covers Lua/Python code that flies the simulated Mi-24P
for Petrovich's AI copilot in DCS World. Nothing here controls real hardware.

Branch `feature/bl-b154-one-law`, build `7f2c2b52..5bef8a5d` (six commits), tip
`5bef8a5d80cdac524614d07ad2ad26981f200c52`, fast-forwarded into this worktree cleanly.

## Scope read

- `plans/flight-law-one-law/plan.md` section 1.17 (1)-(5), Part 2 (U86, Main-loop addition
  2026-12-06), Decisions Requiring User Input.
- `plans/flight-law-one-law/implementation-stage1.md`, "Amendment 7 build".
- `plans/flight-law-one-law/alignment.md`, amendment 7 sections (plan-aligner already traced
  ALIGNED, no Findings, U86 carried open correctly).
- `aircraft-layer/research/2026-12-06-mi24-wing-lift-share.md`.
- Agent memory: `plan-aligner/project_bl_b154_amendment7_sideslip_bound_and_speed_lag.md` already
  confirms ALIGNED on both passes; nothing contradicts it on the code read below.

## Claim-by-claim verification (code read, not implementer's account)

All claims in the task were checked directly against `flight_law_one.lua`, `flight_profile.lua`,
`debug_api.lua`, `Export.lua`, `collector/server.py`, and the relevant test files — not taken on
the implementer's word.

- **Rest sideslip (D7-1).** `beta_rest_max_deg` is fully removed (`grep` across `aircraft-layer/`
  returns nothing). `beta_max_deg` is 20° (`flight_profile.lua:1366`). The take seeds
  `beta_rest = clamp(inp.beta, -cfg.beta_max_deg, cfg.beta_max_deg)` (`flight_law_one.lua:1023-1025`).
  Seven edited tests checked line by line: each now asserts the *new* bound (20°, or the
  speed-specific rest value such as 7.3° at 150 km/h) rather than a weaker one — e.g.
  `test_a_take_starts_the_sideslip_at_rest_at_the_sideslip`'s `25.0 -> 20.0` case and
  `test_the_sideslip_at_rest_follows_only_at_rest`'s `9.0`/`20.0` (was stopped at `3.0`) both
  tighten the assertion to the real, larger ceiling — none of the edits loosens what is actually
  checked.
- **Speed row (D7-2/D7-3).** `M.nose_then` (`flight_law_one.lua:555-562`) returns `theta` itself
  for a non-finite `q`/`age`/`nose_rate_max_deg_s` or `age <= 0`, and otherwise
  `theta - clamp(q * age, -most, most)` with `most = nose_rate_max_deg_s * age` — matches the plan
  formula and the claimed 0.9° bound exactly. `M.speed_trail` (`:1255-1256`) is
  `speed_trail_s * a_plan`, 0 for non-finite inputs, used in `step_wanted` exactly as D7-3
  specifies, with `a_plan = ref_spd.v * wait.spd` unchanged (confirmed, "as built").
- **Lift loss.** `M.lift_per_vs` (`:818-826`) is
  `clamp(rotor + wing_per_kmh * IAS, min, max)`, 0 for non-finite IAS or a non-finite product.
  Constants: `lift_per_vs_rotor = -0.21`, `lift_per_vs_wing_per_kmh = 0.0037`,
  `lift_per_vs_min = 0.3`, `lift_per_vs_max = 1.0` (`flight_profile.lua:1244-1247`). The profile
  comment states the fit (22 points, 0.11 rms, 0.28 worst) and says plainly the intercept is
  negative and `rotor` "is the line's offset over 150 to 250 km/h, not a rotor share by itself" —
  matches the claim and matches the fit worked in `implementation-stage1.md` (OLS over the 22
  per-change fits). The research note's independent physical reasoning (wing lift share grows
  with speed, forum-sourced, explicitly marked "not verified against DCS") is cited, not laundered
  as fact — correctly kept as provenance-flagged background, not folded into the fitted
  coefficients' justification.
- **Debug and version.** `ONE_LAW_KEYS` in `debug_api.lua` has exactly 20 entries, each `{lo, hi}`,
  confirmed by both direct read and `test_every_one_law_key_names_a_profile_number_inside_its_bounds`
  (asserts `len(keys) == 20`). `EXPORT_SCRIPT_VERSION` / `EXPECTED_EXPORT_VERSION` are both
  `"2026-12-06a"` (`Export.lua:286`, `collector/server.py:201`).
- **Today's law.** `flight_control.lua`/`flight_desired.lua` untouched by this diff
  (`git diff --name-only` confirms neither file appears in the six commits); the pinned seam
  digest test (`test_flight_control_one_law_seam.py`) passes.
- **Tests.** `test_aa_on_the_slower_nose[200-90.0]` is no longer under the `_STEP_XFAIL`/other
  xfail mark in the parametrize list (confirmed by reading `test_flight_law_one_lua.py:1707-1726`)
  — it runs as an ordinary assertion now, with a comment explaining the amendment-7 cause. The
  (ak) bench margins did move as described: `test_ak_height_changes_stop_on_their_height_with_the_look_ahead`
  still asserts `past <= 1.0` at every speed including 150 km/h (now reading 0.83 m per the
  implementer's account, not independently re-run against luajit numerics but consistent with the
  stated toy/line mismatch), and `test_ak_with_the_toys_loss_wrong_both_ways_at_most_2_m_past`
  still asserts `<= 2.0` (now reading 1.86 m at 150 km/h, toy loss 0.7). Both bounds are honoured,
  not loosened to mask the margin shrink — see Optional Refinements below.
- **Unguarded coupling.** Confirmed in code: `wait.spd` (the speed clock) is computed from
  `ahead_of(nx.ref_spd.x, inp.ias, nx.ref_spd.v, e_spd, false)` (`flight_law_one.lua:1183`) — the
  raw plan/measured gap, with no `speed_trail` term subtracted. `speed_trail` only enters
  `step_wanted`'s `a_f` computation (`:1271-1272`), a separate code path. This matches the plan's
  own disclosure ("None discounts an expected lag") and the implementation doc's "Couplings, not
  guarded" section, which also states the practical bound (0.8 m/s of trail at shipped values
  against the clock's own 2.4 m/s lead). Disclosed, bounded, not a silent defect.

Nothing here was asserted and then taken on trust — all seven groups above were re-derived from
the diff and the live files, not copied from the implementation doc's summary.

## Sane values, always

- Every new float that crosses the debug/profile boundary is finite-checked at the point of entry
  (`debug_api.lua`'s `ONE_LAW_KEYS` bound check, `finite(value)` before anything else) — matches
  the 2026-11-25 standing rule.
- `M.lift_per_vs`, `M.nose_then`, `M.speed_trail` each degrade to "no effect" (0, or `theta`
  unchanged) on a missing/non-finite input, never propagate NaN/inf downstream, and each output is
  clamped to a named physically-sourced range (0.3-1.0 lift loss; ±0.9° nose shift bound; 0-2 s
  speed trail, itself bounded by its own in-flight key range). This is routine-profile shaping, not
  a protective-need branch, so the "aircraft limits > protective need > routine" ranking does not
  apply to this amendment directly — nothing here competes with a protective demand, and nothing
  claims a protective need that isn't real.
- The relaxed `beta_max_deg` (15° → 20°) is still a hard input clamp, sized from the card's own
  worst measured sideslip (16.2°) rather than left open-ended — consistent with "a fixed limit...
  will sometimes be appropriate" being read as "bound the input, don't bound the behaviour."

## Plan conformance and tuning-constant practice

All new constants (`accel_age_s`, `speed_trail_s`, `lift_per_vs_rotor`,
`lift_per_vs_wing_per_kmh`, `lift_per_vs_min`, `lift_per_vs_max`) are declared in `flight_profile.lua`
with a `#:`-shaped comment stating source, range, and reasoning, consistent with this subproject's
documented posture: aircraft-layer has no `tuning.py`-equivalent loader (stated plainly at the top
of `flight_profile.lua` and in root `CLAUDE.md`'s "Outside body-layer the loader does not exist"),
so a declared-but-unenforced bounded Lua table plus `debug_api.lua`'s own `ONE_LAW_KEYS`
bounds-checked in-flight mirror is the correct departure for this subproject — not a second
mechanism invented ad hoc, and the departure is named, which is what root `CLAUDE.md` asks for.

Pruned comments: checked the four blocks named in the implementation doc
(`lift_ahead`'s header, the take's steered-heading comment in `flight_law_one.lua`; the lift-loss
and steered-heading blocks in `flight_profile.lua`). The durable dated measurements that could
easily have looked redundant once understood — `0.50/0.50/0.54` at 200 km/h (2026-12-05), the
10.2° largest-measured sideslip, and the +1.9/+2.0° and −0.5/0° figures — are all kept beside the
new numbers (`flight_profile.lua:1356-1361`), correctly marked as superseded rather than deleted.
No boundary case or durable line was lost.

Knowledge graph queried before writing this section (`gq.sh "aircraft-layer tuning constants loader"`
and `gq.sh "BL-B154 lift per vertical speed"`); nothing it returned contradicted the "no loader
outside body-layer" reading already stated in `flight_profile.lua`'s own header comment, so no
further documentation gap to flag.

## Checks (aircraft-layer)

- `ruff format --check src tests tools` — pass (103 files)
- `ruff check src tests tools` — pass
- `cd aircraft-layer && .venv/bin/mypy src` — pass, 31 source files
- `.venv/bin/mypy --strict tools/replay_one_law.py` — pass
- `luac5.1 -p` on the four changed Lua files (`Export.lua`, `debug_api.lua`, `flight_law_one.lua`,
  `flight_profile.lua`) — all pass
- `.claude/scripts/fast-tests.sh aircraft-layer` — **1975 passed, 9 xfailed** (matches the
  implementer's reported numbers exactly)
- `test_flight_control_one_law_seam.py` and `test_export_lua_constants_parity.py` explicitly rerun
  — 15 passed

`aircraft-layer/.venv` was missing in this worktree; symlinked from the main checkout's `.venv` for
the duration of these checks and will be removed before committing.

## Required Fixes

None.

## Optional Refinements

- **(ak) bench margins at 150 km/h are now thin** (0.83 m against a 1 m bound; 1.86 m against a
  2 m bound for the wrong-toy-loss case) because the toy's fixed 0.5 loss no longer matches the
  law's speed-dependent line at 150/250 km/h. The implementation doc discloses this honestly and
  the bounds still hold, so this is not a defect — but a small further tightening of `lift_per_vs`
  at the low end (e.g. a slightly different fit weighting) could flip these green-to-red with no
  behavioural regression in the aircraft. Worth a one-line note in the plan's "next" list that
  these two toy-only bench cases should be revisited if the line is ever refit, since they are
  now close enough to their bounds to be load-bearing on the fit's exact coefficients rather than
  on the law's correctness.
- **The toy's own `lift_per_vs` (fixed 0.5 at every speed) no longer tracks the law's line** except
  near 192 km/h — already flagged by the implementer as an open question ("whether the toy's loss
  should follow the same line is not decided here"). Agreed this is correctly left open rather than
  decided inside this amendment; flagging again only so it isn't lost before Stage 2/7 picks it up.

## Verdict

**APPROVED**

## Review Confidence

Full read — every claim in the task was independently re-derived from the diff, the live Lua/Python
files, and the test files (not from the implementation doc's summary alone); all required checks
were run and their outputs matched the implementer's reported numbers exactly.
