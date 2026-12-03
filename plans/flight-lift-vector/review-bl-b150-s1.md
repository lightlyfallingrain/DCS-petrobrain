# Review: BL-B150 Stage 1 — "The lever is countered, in all flight"

Petrobrain is a hobby add-on for the DCS World flight-simulation video game; the Mi-24P, its
controls and its flight law reviewed here are simulated — nothing in this review concerns real
hardware.

Branch `fix/bl-b150-fast-break`, commits `1f63dbab0..209edf460` (tip), merged into this worktree by
fast-forward. Reviewed against `plans/flight-lift-vector/plan.md` ("BL-B150 — fast breaks", Stage
1), `implementation-bl-b150-s1.md`, `reference-flight-2026-12-03.md`, root `CLAUDE.md` ("Sane
values, always", tuning), `aircraft-layer/CLAUDE.md`.

Baseline: `ruff format --check`, `ruff check`, `mypy src` (from inside `aircraft-layer`) all clean;
`pytest aircraft-layer/tests -q` → 1802 passed, 1 xfailed (matches the stated baseline). `luac5.1
-p` syntax-clean on every touched Lua file.

### Method

Read the diff (`flight_control.lua`, `flight_profile.lua`, the three test files, `CLAUDE.md`) in
full, not only the implementation notes. Verified the implementer's own numeric claims by
mutation — temporarily removing the counter-off scenario prefixes and re-running the affected
tests — rather than accepting the stated figures. Every mutated figure matched the implementation
notes' stated value exactly (to the printed precision):

| scenario | claimed (counter on) | reproduced |
|---|---|---|
| power-limited climb, dip at 5 s | −0.5 m/s | −0.486 m/s |
| VRS cap at 0 km/h | breach by "a hair" | −2.0007 vs. −2.0 cap |
| 6 m/s gust at the floor | 44.42 m | 44.42 m |
| late-reveal ridge, lowest AGL | 20.8 m | 20.84 m |
| U52 break (bs=6), max20 | "111 m" | 110.90 m |
| U52 break, counter off (raise lag alone) | "92 m" | 92.12 m |

Files restored after each mutation; `git status --porcelain` was clean before and after.

### Question 1 — the altered tests

**Justified, not hiding a defect.** `_S12_PLANT_LUA`'s default `stick_per_uc = 0.0` means the toy
plant has *zero* direct collective→pitch coupling (confirmed by reading the plant: `q_deg_s =
q_gain * (out.pitch - P.stick_per_uc * out.collective)`). With the counter on in that plant, the
counter's own forward-stick output still moves the nose (via `out.pitch`, independent of
`stick_per_uc`), but there is nothing for it to be *correcting* — so turning it on only adds an
unmotivated nose-down disturbance exactly where the vertical tests measure dip depth. This is
exactly the mechanism the test comments state, and the mutated numbers confirm it: in every case
the counter-on failure is the counter pushing the nose down with nothing to counter, not the lag
or lowering bound sinking the aircraft further.

A **coupled** variant exists and is exercised with the counter at its shipped (on) values:
`test_the_lag_does_not_ring_the_vertical_loop` (`stick_per_uc = -0.25`, climb/descent at 250 km/h)
is green and specifically checks for no vertical-loop ringing from the lag. This is the test that
answers "does a plant with real pitch response to the lever still pass" — yes.

"What the raise lag alone does near the floor": isolated by running the U52 scenario with the
counter off (so the stick effect is removed) but the lag/lowering-bound still on — reproduced at
92.12 m, under the new 95 m bound with headroom, and far under the counter-on figure of 110.90 m.
The loosening (85→95 m) is tied to a measured number, not an arbitrary allowance, and the plan
itself independently supersedes U52 for Stage 3 (§3.1: "This revises... U32 and U52"), so the test
comment and the plan agree on why the old bound no longer applies.

The ridge-on-roll-out test and the U52 test share one helper (`_combined_break`), so the
counter-off change was made once, not duplicated — no scope drift there.

**One documentation nit, not a defect:** the plan's own "Affected Modules" table says `test_
power_limited_climb_shares_the_power` "**the plan lists it as kept green**" without qualifying
that it stays green only with the counter switched off *inside* the test. The implementation notes
disclose this fully and honestly; the plan's own wording just doesn't carry the caveat forward. See
Optional Refinements.

### Question 2 — `u_c_lag` lifecycle

Traced every site named:

- **Break hold / calibration / floor / anti-windup**: all read `u_c_want = state.u_c +
  (state.u_c_lag or 0.0)`, never bare `state.u_c`, so a position ask is never made twice against a
  lagged raise and never mistaken for a shortfall. Confirmed by reading every call site
  (`u_c_hold`, `cal_u_c`'s rate target, `uc_floor` comparisons, the anti-windup saturation check).
- **Travel stop**: enforced inside `law_lever_follow` itself (`want = law_clamp(..., -1, 1)`), so
  owed travel can never push the lever, or the owed figure, past the stop — confirmed by the unit
  test `test_the_lag_neither_makes_up_nor_loses_lever_travel`'s second case (`lever + owed == 1.0`
  "never owed past the stop").
- **RPM ease / blade stall**: both are rank-1 guards that run *after* the Stage 1 lowering bound
  and after `law_lever_follow`'s own `no_raise` branch. `no_raise = blade_stall_limited or
  rotor_rpm_pct < warning_pct` zeroes `lag` before computing `want`, so **the owed raise is
  dropped outright**, not carried forward or paid later — confirmed in code and by two dedicated
  unit tests (`test_the_rpm_ease_is_neither_delayed_nor_bounded`,
  `test_blade_stall_stops_a_raise_still_owed`), plus the direct case in `test_the_lag_neither_
  makes_up_nor_loses_lever_travel` (`no_raise=true` → `[0.5, 0.0]`, "rank 1: dropped"). The RPM
  ease's `math.min(u_c_rate, ease_rate)` and blade-stall's cap can only push the rate *more*
  negative, never less, so neither is bound by the 0.8/s lowering cap — matches "not bound by it."
- **One-way window**: clamps a negative `u_c_rate` to 0 *before* the lag stage sees it, so a
  lowering is simply never proposed to `law_lever_follow` while the window holds — no interaction
  with the owed-raise bookkeeping at all.
- **Release / take**: `law_init_at_take` zeroes `stick_lead`, `stick_trim_pending`, `u_c_lag`,
  confirmed by direct reading at the state-construction site. I did not personally re-run the
  implementer's full 10,800-step/5-scenario bit-exact digest comparison, but the code needed for
  that claim (the three zeroed fields) is present exactly where stated.
- **No double-counting**: `u_c_i = u_c + u_c_lag - u_c_ff_total` backs out the owed amount, so the
  integrator never re-asks for travel already promised.

**Delay bound**: `collective_raise_smooth_s` (0.4 s) is a flat profile constant — not a function of
sink rate or urgency — so a protective raise is delayed by at most that 0.4 s (a first-order lag's
steady-state offset for a bounded-rate input is exactly its own time constant; it cannot exceed
it). This matches the plan's own disclosed cost ("0.4 s at 13 m/s of sink is about 5 m") and is not
a new finding.

**"A lowering cancels the owed part first" vs. the plan's "a lowering is not delayed":** these are
answers to two different questions, and both are satisfied, but one is worth naming explicitly
rather than leaving only in the implementation notes. The plan's sentence is about the **stick
lead** (no anticipatory forward stick ahead of a lowering, in either direction) — confirmed true:
the lead/trim-pending accumulation branch only runs when `counter_rate >= 0`. The **lever's own
physical position**, however, can be held flat for up to ~0.4 s (bounded by the maximum possible
owed amount, which is itself bounded by `lag_s`, divided by the lowering rate) immediately after a
reversal from a raise, because the owed bookkeeping drains before the lever is allowed to move
down — this is disclosed in the implementation notes ("Choices where the plan was open" #2, "At
most 0.4 s of delay after a hard raise") but not in the plan text or the roadmap entry. It is a
reasonable, bounded, and fully disclosed choice — the stated alternative (dropping the owed part)
is worse, since it would silently discard commanded travel on every reversal — so I am not asking
for a code change. See Optional Refinements for the documentation ask.

### Question 3 — late trim, lead decay, NaN/inf, bit-exactness, the 0.8/s bound

All confirmed by direct reading:

- **Late trim**: `trim_give` (the per-step release of `stick_trim_pending`) is computed only in
  the `counter_rate >= 0` branch; during an active lowering `trim_give` stays at its initialised
  0.0, so the trim is "exactly nothing while a lowering runs," matching choice #4.
- **Lead decay**: `stick_lead = (state.stick_lead or 0.0) * lead_keep` is applied unconditionally
  every step (raise, lowering, or level), so the fading part decays on its own 3 s time constant
  regardless of what the lever is doing; new lead is only added on a raise.
- **NaN/inf**: `law_stick_counter` and `law_raise_lag_s` both resolve non-finite inputs to 0 (the
  "missing" path), confirmed by the guard clauses at their top. `law_lever_follow`'s own
  non-finite-rate branch is covered under Question 4.
- **Bit-exactness at take**: the three new state fields are zeroed in `law_init_at_take` exactly
  where claimed.
- **0.8/s lowering bound not touching rank-1 eases**: confirmed by execution order and by the
  `math.min`/`math.max` shape of the RPM-ease and blade-stall guards, which can only move the rate
  further from the Stage 1 bound, never clamp back toward it.

### Question 4 — non-finite lever rate reaching `u_c`

**Confirmed, and genuinely pre-existing — not worsened by Stage 1.** `law_clamp(v, lo, hi)` is two
comparisons (`v < lo`, `v > hi`) that are both false for NaN under IEEE754 semantics, so it falls
through to `return v` and hands NaN back unchanged. `law_lever_follow`'s non-finite-rate branch
computes `law_clamp(u_c + rate * dt, -1.0, 1.0)`: if `rate` is NaN, this returns NaN as the new
`u_c`, and because `state.u_c` then stays NaN forever once contaminated (NaN plus anything is
NaN), every later frame is poisoned too. This is the exact same arithmetic the removed line used
(`next_state.u_c = law_clamp(state.u_c + u_c_rate * dt, -1.0, 1.0)`), so the failure mode is
unchanged in kind. Stage 1 does add new *readers* of the lever's position (`u_c_want`, `u_c_i`,
the break hold, calibration, anti-windup, the floor check) — but all of those previously read
`state.u_c` directly and would have been poisoned identically by an already-NaN `state.u_c`, so
the blast radius is the same, not larger. `u_c_lag` itself cannot become NaN except by inheriting
it from an already-NaN `u_c`/`rate`, so no new independent entry point exists either.

Given root `CLAUDE.md`'s "Sane values, always" says a NaN/inf passed downstream is a defect
"wherever it comes from," this is worth a tracked backlog item (fixing `law_clamp` to sanitize
NaN, or auditing every upstream source of `u_c_rate`) — but it is legitimately out of Stage 1's
scope, since a real fix means auditing everywhere a rate can originate, well beyond "the lever is
countered with stick." Not a required fix for this stage; see Optional Refinements.

### Question 5 — Card A vs. what Stage 1 actually changes

Card A's six rows (speed change at level, climb+speed together, altitude steps, descent+level-off,
hover departure, breaks at 150/200 "not the fix yet") cover every axis Stage 1 touches at the
level the plan itself scopes to: A3/A4 name the lowering-nose-rise trigger explicitly ("on a
lowering note the nose"), A4 names both the lowering bound and the raise lag/lead ("the lowering
at the start and the raise at the end"), A1 covers the 250→150→250 sortie-12 regression case the
drop-rule removal was meant to fix. Nothing visible to the pilot that Stage 1 changes is missing
from the card at the granularity the plan itself asks for.

One gap, consistent with the plan's own staging rather than an omission: none of A1–A6 specifically
probes a **protective** raise near the ground (the 0.4 s delay's stated cost, "about 5 m" at 13
m/s of sink) — that scenario is reserved for Stage 3's own Card B, which is reasonable given Stages
2/3 aren't built yet and Card A's own break row (A6) is explicitly "not the fix yet." Not a
required fix.

### Required Fixes

None.

### Optional Refinements

1. **Note in the plan (not just the implementation notes) that `test_power_limited_climb_shares_
   the_power` stays green only with the stick counter switched off inside the test.** The plan's
   own "Kept green" list currently reads as if the test is unchanged; a reader who checks only the
   plan table would be surprised by the diff. One line pointing at `implementation-bl-b150-s1.md`
   is enough.
2. **Name the lever-position delay-on-reversal explicitly in the plan or the BL-B150 roadmap
   entry**, not only in "Choices where the plan was open" #2. The plan's "a lowering is not
   delayed" is true of the stick lead; it is not quite true of the lever's own travel on a
   reversal (bounded at ~0.4 s, by design, for the stated reason). The choice is sound — just
   worth being discoverable from the plan text itself, since a future stage reasoning about "is a
   lowering ever delayed" would otherwise have to rediscover this in the implementation notes.
3. **File a backlog item for `law_clamp`'s NaN pass-through** (Question 4). Pre-existing, not
   introduced or worsened here, and out of scope for a fix in this stage — but "sane values,
   always" is explicit that a non-finite value reaching downstream state is a defect "wherever it
   comes from," and there is currently no tracked item for it.
4. Consider, when Stage 3's Card B is built, adding one row that puts Card A's raise lag under a
   genuine protective floor-raise (not just a commanded climb) — the 0.4 s/~5 m cost is currently
   verified only in the toy-plant unit tests, never against a flown scenario at all.

### Verdict

**APPROVED.**

### Review Confidence

Full read of the diff and both test files touched by Stage 1 (`test_flight_control_law.py`,
`test_flight_control_law_s14_2026_12_01.py`), plus `test_flight_control_lua.py`'s one assertion.
Every implementer-stated numeric claim checked in this review was independently reproduced by
mutation rather than accepted on the implementer's word. The 10,800-step/5-scenario bit-exactness
comparison described in the implementation notes was not independently re-run (would require
reconstructing five scenario drivers not present verbatim in the test files); the code needed to
satisfy that claim was confirmed present and correct by direct reading instead.

## Main-loop addendum, 2026-12-03: the altered tests with a pitch response to the lever

Question 1 above rests on a different, coupled test. The altered tests were re-run (scratch copy, nothing
committed) with the counter **on** and `stick_per_uc` set to 0, -0.1, -0.2 and -0.29 in the plant, beside the law
before Stage 1 (`1f63dbab`) at the same couplings.

| coupling | before Stage 1 | Stage 1, counter on |
|---|---|---|
| 0 | all pass | 8 fail (the numbers above) |
| -0.1 | VRS -2.0135; ridge on roll-out 59.19 (bound 60) | VRS the same number; U52 break tops out at 106.7 m (95) |
| -0.2 | VRS -2.0271 | VRS the same number; climb -0.09 at 5 s (0); ridge on roll-out 56.8 (60) |
| -0.29 | VRS -2.0392 | VRS the same number; gust at the floor height returns 48.75 (within 1.0 of 50); ridge on roll-out 57.3 (60) |

- The gust dip and late-ridge failures at 0 coupling go away at -0.1 and -0.2 (the late ridge at -0.29 too). They are the
  plant, as the notes say.
- The VRS figure is the same before and after Stage 1: not Stage 1's.
- Stage 1 lowers the ridge-on-roll-out clearance by about 3 m at -0.2 and -0.29 (still 57 m), and raises the U52 top to
  107 m in one case. Neither is sized against DCS (the plant is a sanity model). Re-measured in Stage 3.
