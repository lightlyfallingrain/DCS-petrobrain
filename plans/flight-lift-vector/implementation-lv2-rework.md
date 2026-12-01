### Implementation Summary

Implemented the three LV-2 rework sections in `plan.md`, in order: "LV-2 rework amendment
(2026-11-28)" (sections B–G, tuning, Implementation Plan, Tests, card), "LV-2 rework — BE6
amendment (2026-11-28)" (D.4a, its revised Implementation Plan step, tuning addition, two new
tests, the card's low-entry row), and "LV-2 rework — sink signal correction (2026-11-28, plan check
R2)" (both the D.1 sink lead and the D.4a easing re-pointed at `measured.w_mps`, plus the long-break
test). Base: `git rev-parse HEAD` was `aeff5faa` (this worktree had started from `main`, not the
branch); per the dispatch instructions, created `lv2-rework-impl` at the expected tip `132b92ff`
(confirmed reachable, verified `git log` shows it is the plan-only commit chain this task names)
and built on it. Harvesting this onto `feature/bl16-lift-vector-law` is the main loop's job.

### Beyond the plan (labelled, not silent)

Three diagnostic-only fields and one function export, none specified by the plan's own
Implementation Plan steps, added for the same reason this file's existing `dbg_r_d`/`dbg_u_c_rate`/
etc. were: the new mechanisms (`break_release`, the applied `break_drop`, `recovery_phi_scale`)
were otherwise invisible to a toy-plant test or a flight trace.

- `next_state.dbg_break_release` — D.1's release fraction, read off directly rather than
  re-derived from `measured.h_m`/`break_entry_h_m`/`measured.w_mps` in every test.
- `next_state.dbg_break_drop` — the ACTUAL collective drop applied this frame (`break_release *
  break_drop`, zero while terrain-bound or not a break), not the un-gated `break_drop` local.
- `next_state.dbg_recovery_phi_scale` — D.4a's own easing term, before the `math.min` with D.4's.
- `M.law_lift_length_g = law_lift_length_g` — exported for the same reason `law_turn_rate_at_bank`
  already is (module header's own "exported for a dedicated unit test" pattern): a toy-plant test
  reads the lift length the law settled on from the persisted `dbg_a_f_d`/`dbg_a_r_d`/`dbg_a_u_d`
  fields via the SAME formula `law_update` itself uses, rather than re-deriving it.

None of the four is read by any `law_*` function and none travels the wire — same posture every
existing `dbg_*` field already has.

### Files Changed

- `aircraft-layer/dcs-export/Petrobrain/flight_profile.lua`:
  - `break_max_bank_deg`: 60.0 → 30.0 (section B). The old comment's own justification for 60° was
    now-stale reasoning for a value this pass changes, so it was replaced rather than kept — per
    the project's "prune the comment you are standing next to" rule — with the rework's own
    reasoning and the dated, verbatim sortie-failure account; the superseded 60° reasoning is not
    worth keeping verbatim since it justified a value no longer shipped (not a "why the code is
    odd" line, a "what the old value was for" line, which git/the plan's own superseded-section
    history already carries).
  - `break_height_give_band_m`: comment updated for the role widening (D.1, "the one release
    fraction feeding the whole attitude manoeuvre") — value unchanged (30.0).
  - Six new tunables added after `break_height_give_band_m`: `break_recovery_lead_s` (4.0),
    `break_collective_drop_frac` (0.25), `break_drop_speed_scale_min` (0.5),
    `break_drop_speed_low_kmh` (110.0), `break_drop_speed_high_kmh` (180.0),
    `k_phi_recovery_ease` (0.1) — exactly the plan's own "Tuning constants" table, both amendments'
    additions together. Lua-edited data like every other field in this table (module docstring: no
    `lo`/`hi` bounds enforced here); none travels the wire or enters `flight_control.lua`'s
    `FC_LIMIT_BOUNDS` — confirmed by reading that table in full before adding anything.
- `aircraft-layer/dcs-export/Petrobrain/flight_control.lua`:
  - `law_apply_goal` — `break_entry_ias_kmh` added everywhere `break_entry_h_m` already is (the
    Co-moving Fields table): cleared in the `goal.turn` branch, snapshotted from `state.measured_
    ias_kmh` (or cleared) in the `goal.heading_deg` branch, under the same `goal.turn_rate_deg_s ~=
    nil` condition.
  - `law_init_at_take` — `measured_ias_kmh` seeded at take (`measured.ias_mps * 3.6`), alongside
    `measured_v_t_mps`; `break_entry_ias_kmh = nil` added to the fresh-activation defaults.
  - `law_update`:
    - `is_break` (local, `state.rate_override_deg_s ~= nil and state.break_entry_h_m ~= nil`)
      replaces the inline condition everywhere it previously appeared duplicated, and is the one
      place `break_release` (D.1) is computed — hoisted right after `break_floor`, reading
      `measured.w_mps` for the sink lead (sink-signal-corrected form; the plan's own R1-stage text
      read `state.w_ref` and was corrected before this pass started).
    - `a_u_d` (section C) renamed to `a_u_d_ordinary`, with the blended `a_u_d` computed from it
      (D.2): `a_u_d_ordinary` unconditionally while `terrain_binding`, `(1 - break_release) *
      a_u_d_ordinary` while `is_break` and not terrain-bound, `a_u_d_ordinary` otherwise.
    - `u_c_ff` (section E) gets the explicit drop subtracted (D.3): `break_drop` computed from
      `state.break_entry_ias_kmh`'s own speed-scale schedule (guarded nil-safe — `is_break and
      state.break_entry_ias_kmh ~= nil`), the ACTUAL applied amount (`break_release * break_drop`,
      zero while terrain-bound) both subtracted from `u_c_ff` and cached to `dbg_break_drop`.
    - `effective_shortfall` (D.4) re-pointed at `break_release` directly (`shortfall * (1 -
      break_release)` while `is_break`) rather than the old, independently re-derived `height_
      available_frac` local — same formula, same effect, one release fraction now feeding both.
    - `recovery_phi_scale` (D.4a, BE6 amendment) added immediately after D.4's own `phi_scale`
      computation, combined by `math.min`; reads `measured.w_mps` (sink-signal-corrected) for
      `sink_being_arrested_mps`, floored at `limits.max_turn_bank_deg / profile.break_max_bank_deg`.
    - Settling-clear block (section E): `break_entry_ias_kmh` cleared alongside `break_entry_h_m`;
      `next_state.alt_goal_m` rewritten to the height reached (`measured.h_m` for an AGL goal,
      `measured.asl_m` for baro) — Decision 29 REVISED, the one place this amendment writes `alt_
      goal_m` from inside `law_update`.
    - Anti-windup (section F, `t_p`/`t_r`): the freeze condition now also checks an estimated
      COMBINED output (`state.t_p/t_r` plus the same proportional/damping terms `law_outputs`
      itself uses), OR'd with the existing own-bound check — applies in every regime, not gated on
      `class == "break"`.
    - `next_state.measured_ias_kmh = ias_kmh` cached every frame, alongside `measured_v_t_mps`.
- `aircraft-layer/tests/test_flight_control_law.py` — see Tests Added/Changed below.
- `docs/acceptance/2026-11-28-bl16-lv2-rework-card.md` (new) — the plan's own card section,
  combined with the BE6 amendment's revised low-entry row.

### Tests Added

New classes, each against the shipped `flight_profile.lua` (via `dofile`), per the plan's own
"Tests" lists (the LV-2 rework amendment, the BE6 amendment, and the sink-signal-correction's own
addition):

- `TestLV2ReworkBankAndLiftLength` — three card speeds; the lift length the law settles on
  (`law_lift_length_g` against the persisted `dbg_a_f_d`/`dbg_a_r_d`/`dbg_a_u_d`) plateaus near
  `1/cos(30°) ≈ 1.1547` during the mid-turn window, away from the floor.
- `TestLV2ReworkReleaseCollectiveOffset` — `dbg_a_u_d` reads ~0 and `dbg_break_drop` reads the full
  0.25 while released; a real, physically-simulated toy plant (the same "collective deflection from
  trim" technique `TestClimbTakeoverStoppingHeight` already uses) genuinely sinks, never saturates,
  and never rises while the override is still active (checked only during the RELEASED phase — the
  ordinary vertical loop's own closed-loop ringing once the break settles is unrelated, expected
  behaviour, not this amendment's "never oscillates" claim).
- `TestLV2ReworkSpeedScaledDrop` — 110 km/h entry's drop is exactly half the 200 km/h entry's.
- `TestLV2ReworkBE7NoMarginFromEntry` — `break_release` reads well below 1 from the first frame at
  a low-margin entry, `a_u_d` already tracks (most of) the ordinary value, and the lift length
  still plateaus near the cap.
- `TestLV2ReworkRecoveryBeforeTheFloor` — at the same fixed margin, an injected fast sink rate
  pushes `break_release` below the value a static 30 m band alone would give (the sink lead
  genuinely widens the band before the fixed floor would).
- `TestLV2ReworkTerrainOverride` — `terrain_binding` forced via a `{d, T}` look-ahead point
  overrides D.2/D.3 outright (`a_u_d` full ordinary, `break_drop` zero) regardless of
  `break_release`.
- `TestLv2ReworkRollOut` — once the break settles, `alt_goal_m` becomes the height reached (not the
  pre-break standing goal), and a later altitude command still works normally.
- `TestLv2ReworkAntiWindupCombinedOutput` — an extreme `measured.pitch_deg`/`bank_deg` reading
  drives the combined output past ±1 while `t_p`/`t_r` themselves start at 0 (from the take); each
  freezes the very frame the combined estimate saturates.
- `TestLv2ReworkBE6BankEase` — a developed sink with falling margin eases `recovery_phi_scale`
  below 1, floored at the ordinary-cap share (2/3); BE7 (no margin, no sink ever develops) stays at
  1; the scale returns to 1 on its own once the sink is arrested (`measured.w_mps` back to 0).
- `TestLV2ReworkSinkSignalCorrection` — `state.w_ref` pinned at 0 (simulating a settled shaper
  reference) while `measured.w_mps` carries a real sink, at a margin picked so the fixed 30 m band
  would already read saturated but the sink-widened band has not yet — confirms the lead/easing
  read the real sink, not the settled reference.

### Tests Changed (pre-existing, same mechanism this pass rewrites)

Every pre-existing BREAK-class toy-plant test depends on the collective/vertical-channel design
this pass supersedes — the plan's own regression statement explicitly exempts break-class tests
("bit-identical... for every non-break... test", break tests are not covered by that guarantee).
Updated, with the reasoning recorded in each test's own docstring (not repeated here):

- `TestBreakHeightFloor` — both tests rewritten. `h_ref` now transiently overshoots the break floor
  (measured ~15–17 m in these scenarios) before converging to it exactly, because the collective-
  saturation side effect that used to bound `|w_ref|` (via the M3 power governor) no longer engages
  for a RELEASED break — the floor is still the attractor, it is no longer collective-saturation-
  protected from an undershoot on the way there. The second test's premise ("free to chase the old
  goal again" once settled) is flatly superseded by Decision 29 REVISED (section E) — rewritten to
  check only that the floor stops *applying* once settled, with a pointer to the new `TestLv2Rework
  RollOut` for the rewrite's own behaviour.
- `TestLV2BreakFloorIsBreakOnly` — same overshoot-then-converge rewrite, against `f_eff` instead of
  the entry-height-loss budget.
- `TestBreakTurnChannel` — bank threshold lowered 35→25°; `test_220_kmh_break_is_steeper_than_150_
  kmh` renamed and inverted (`test_220_kmh_break_reaches_the_same_fixed_bank_cap_as_150_kmh`): at
  30° the cap binds identically at both speeds (unlike 60°, which bound more loosely at higher
  speed), so "higher speed → more bank" is now the WRONG property to assert — the toy plant instead
  confirms section B's own "fixed regardless of speed."
- `TestLV2BreakBankRateCap::test_cap_does_not_bind_below_88_kmh...` → renamed `..._near_hover...`,
  re-picked at 15 km/h (was 70): at 30° the bank-derived rate is lower at any given speed than at
  60°, so the speed below which the cap stops binding is now much lower.
- `TestLV2HeightGivesFirst::test_height_to_spare_suppresses_pitch_back_and_bank_easing` — with
  `break_release = 1`, `a_u_d` is blended to 0, so the large commanded climb this scenario forces no
  longer produces a strongly positive nominal collective rate for the rotor-RPM-warning guard to
  ease FROM — raw `shortfall` drops from ~0.49 to ~0.3 (the guard's own unconditional ease, measured
  against a near-zero nominal rate instead of a large positive one), not literally zero. `effective_
  shortfall` still reads ~0, the thing the test is actually about.
- `TestLV2BreakShaperBandwidth` — class docstring and both affected tests updated for the 60→30°
  value change: `max_bank` now plateaus at the SAME ~33.7° at all three card speeds (not a value
  that grows with speed, as it did at 60°); the break-vs-ordinary speed-up narrows from <0.5× to
  ~0.61–0.65× `t90_ordinary` (a shallower bank at the same 40°/s override ceiling takes a little
  longer to reach 90% of a smaller turn).

### Checks

(aircraft-layer/ only — world-model/ and body-layer/ untouched)

- `ruff format --check`: pass (one file needed `ruff format`, applied; re-checked clean)
- `ruff check`: pass
- `mypy src` (run from inside `aircraft-layer/`): pass, no issues (no Python source changed this
  pass; tests are not in mypy's scope per this subproject's own Commands)
- `luac5.1 -p` on every `dcs-export/*.lua` and `dcs-export/Petrobrain/*.lua`: pass
- `GETGLOBAL` scan (`luac5.1 -l -p flight_control.lua`) — every name is a genuine DCS API, Lua
  stdlib, or an existing project module/helper; nothing added by this pass reads an undeclared
  local as a global
- `pytest aircraft-layer/tests/test_flight_control_law.py`: 150 passed (133 pre-existing +
  17 new, across the eleven new classes above)
- `pytest aircraft-layer/tests -m "not slow"` (the full non-slow suite, exceeding the fast-tests
  smoke-plus-targeted requirement): 1345 passed, 128 s
- `pytest aircraft-layer/tests -m "slow"`: 0 selected (no `slow`-marked tests exist in this
  subproject currently)
- Targeted flight-law/toy-plant files run individually (`test_flight_control_law.py`, `test_flight_
  control_lua.py`, `test_flight_control_estimator.py`, `test_flight_desired_lua.py`, `test_dcs_
  export_lua_syntax.py`, `test_dcs_export_lua_local_order.py`, `test_export_lua_constants_parity.py`):
  448 passed

### Notable Discoveries

- **The pre-rework collective-saturation side effect was quietly load-bearing for a floor
  guarantee nobody had named as depending on it.** `TestBreakHeightFloor`'s "h_ref never chases
  below the break floor" passed, pre-rework, only because the OLD design's full-strength vertical
  demand reliably saturated collective (floored it at −1), which tripped the M3 power governor's
  own `|w_ref|` clamp as a side effect — not because anything in the law explicitly protects the
  shaper's own reference from overshooting a floored target under saturation. Once D.2 reduces that
  demand to ~0 while released, the side effect stops firing and the shaper's pre-existing (and
  otherwise never-exercised) overshoot-under-saturation characteristic becomes visible: ~15–17 m
  past the floor in these scenarios, always converging back to it exactly. Flagging this because
  the live card's own near-floor/BE6 rows are where this would matter in practice, and because nothing
  in the plan's own Risks section named it — the risk section's own "the near-floor safety net is now
  the only mechanism standing between a genuinely under-powered recovery and the floor" is adjacent
  but not quite this: that is about collective-rate shortfall, this is about the ALTITUDE REFERENCE's
  own overshoot, upstream of collective entirely.
- **A toy-plant test that drives a heading-rate shaper but never updates `measured.psi_deg` silently
  inflates the settled turn rate forever**, via the heading-error feedback term `k_heading_track *
  (psi_ref - measured.psi_deg)` — the shaper's own reference (`psi_ref`) converges correctly, but
  `r_d` (the law's actually-commanded rate, which `a_r_d`/`n_d` read) keeps growing without bound if
  `measured.psi_deg` never closes the loop. Cost five of this pass's own new tests a round of
  debugging before being traced to this (not a law bug — a scenario-construction gap specific to
  these new direct-state tests, which this file's own pre-existing closed-loop drivers already
  avoid by integrating `measured.psi_deg` every step).

### Reviewer required fix 1 — the real-aircraft floor test (2026-11-28)

`review-lv2-rework.md` required fix 1: no test proved the real, physically-simulated aircraft
(`measured.h_m`) ever stays above the break floor in a long released break — the plan's own R2 test
("a long released break (>= 30 s, toy plant sinking steadily)... the floor is never crossed") was
never built. Added `TestLV2ReworkRealAircraftNeverCrossesTheFloor` to
`aircraft-layer/tests/test_flight_control_law.py`, reusing `TestLV2ReworkReleaseCollectiveOffset`'s
integrated-plant technique (collective deflection from trim drives `measured.w_mps`/`h_m`) through
a full RELEASED -> RECOVERING cycle, with the bank/heading loop closed the same way
`TestLv2ReworkRollOut` closes it, and checked against `measured.h_m` directly rather than
`state.h_ref`. One-line notes added to `TestBreakHeightFloor` and `TestLV2BreakFloorIsBreakOnly`
pointing at the new class, since their own driver never advances `measured.h_m` (per the reviewer's
own finding) and extending those two adversarial, forced-goal scenarios to integrate a real plant
would either be redundant with the new class or conflate two different concerns (the shaper's own
`h_ref` overshoot vs. real-aircraft floor safety).

**The pre-existing undamped toy plant (`TestLV2ReworkReleaseCollectiveOffset`'s own
`w_dot = plant_w_gain * (u_c - trim)`) is numerically unstable past the point a break settles** — the
reviewer's own note, confirmed directly: nothing opposes `w_mps` once the law's own feedback stops
dominating, so a run long enough to reach RECOVERING and settle diverges. Fixed, for this new test
class only, by adding a plain `1/s` decay term on `w_mps` (`plant_w_damping`, not a measured
aerodynamic value — same posture as every other toy-plant gain in this file). Confirmed (during
implementation, via a standalone `luajit` probe, not committed as a test) that the findings below
reproduce across 0.1/0.15/0.2/0.3 alike, so the exact damping value is not doing the work.

**Finding: a break entered with an already-developed sink at a low-margin entry CAN cross the
floor.** This is a design gap, flagged for Architect, **not patched in this pass** — per this
task's own instruction. Measured directly:

| entry AGL | floor | margin at entry | speed | initial `w_mps` | damping | min margin reached |
|---|---|---|---|---|---|---|
| 300 m | 200 m | 100 m | 220 km/h | 0 (none) | 0.15 | +22.6 m (never crosses; `t_settled` ~34 s) |
| 70 m | 40 m | 30 m | 150 km/h | 0 (none) | 0.1 | +20.8 m (never crosses) |
| 70 m | 40 m | 30 m | 220 km/h | **−8 m/s** | 0.1 | **−7.8 m** (crosses) |
| 70 m | 40 m | 30 m | 220 km/h | −6 m/s | 0.1 | +1.2 m (does not cross — close) |
| 70 m | 40 m | 30 m | 220 km/h | −10 m/s | 0.1 | **−22.5 m** (crosses, worse) |
| 70 m | 40 m | 30 m | 150 km/h | −8 m/s | 0.1 | **−8.0 m** (crosses; speed is not the lever) |
| 70 m | 40 m | 30 m | 220 km/h | −8 m/s | 0.2 / 0.3 | **−7.5 m / −7.1 m** (crosses regardless of damping) |
| 250 m | 150 m | 100 m | 220 km/h | −10 m/s | 0.1 | +3.7 m (does not cross — more margin absorbs it) |

A no-sink low-margin entry (row 2) and a developed-sink generous-margin entry (never tried past
the 250 m/−10 m/s row, which stayed clear by only 3.7 m) do **not**, by themselves, cross the
floor — it is the combination (low margin AND an already-established sink at the instant the break
is commanded) that does, and the crossing is present across the full damping sweep and both test
speeds, so it is not an artifact of the test plant's own damping choice.

**The mechanism, traced frame-by-frame** (70 m entry, 220 km/h, `w_mps = -8.0` at take, damping
0.1): `break_release` collapses from ~0.86 to 0 by t ~= 4 s as the sink-widened band saturates
almost immediately (the margin is already shrinking at 8 m/s from the first frame, not building up
from rest the way the no-sink scenarios do) — this is D.1 working as designed, handing control back
to the ordinary, height-tracking `a_u_d` well before the margin itself exhausts. Collective rises
toward ~0.29 above trim, nowhere near saturation (`collective_enabled`'s own ±1 bound) — **this is
not a collective-authority ceiling.** But the real aircraft's own inertia (the plant's finite
vertical acceleration per unit of collective, same gain `TestLV2ReworkReleaseCollectiveOffset`
already uses) means several more seconds of continuing, decelerating sink before `w_mps` actually
crosses zero — by which point the 30 m margin available at the moment the break was commanded has
already been spent. This is the reviewer's own suspected mechanism (`a_u_d_ordinary`'s
`k_alt_error * (h_ref - measured.h_m)` term, once `h_ref` has itself overshot below the floor,
pushing MORE descent rather than less) made concrete through a scenario rather than reasoned about
from the diff — though the probe above shows the ordinary-tracking handoff itself (not necessarily
`h_ref`'s own overshoot) is sufficient to produce the crossing; distinguishing the two would need a
further probe this task did not run.

Committed as `test_a_developed_sink_at_a_low_margin_entry_crosses_the_floor`,
`xfail(strict=True)` — if a future fix makes it pass, that is the signal to update this entry, not
to delete the test.
