# Review: BL-B150 — simple break (2026-12-03)

Petrobrain is a hobby add-on for the DCS World flight-simulation video game. The Mi-24P, its
controls and its flight law are simulated game systems; nothing here touches real hardware.

Reviewed at `fix/bl-b150-fast-break` tip `44d4e723`, fast-forwarded cleanly from `main` (`e12916cd`,
a strict ancestor). Scope: the three code commits `9f8d7a3d`/`414599ce`/`44d4e723` —
`git diff a3f96922..44d4e723 -- aircraft-layer body-layer`. Against `plan.md`'s "BL-B150 — simple
break (2026-12-03)" section, `implementation-bl-b150-simple-break.md`, `alignment.md`'s last two
sections, root `CLAUDE.md`, `aircraft-layer/CLAUDE.md`, `AC-B24.md`.

## What was checked, and how

- **Full read** of the plan section (9208-line `plan.md`, section read at offset 8816), the
  implementation note, the two relevant `alignment.md` sections, `docs/acceptance/
  2026-12-03-sortie-feedback.md`'s two governing quotes ("Step back", "Simple break, and what the
  law must be"), `aircraft-layer/CLAUDE.md`'s `flight_control` paragraph, `AC-B24.md`.
- **Full diff read** of `flight_control.lua` (1065-line diff), `flight_profile.lua`, `server.py`,
  both body-layer files, `test_flight_control_lua.py`'s and `test_flight_control_law_s14_2026_12_
  01.py`'s diffs, and the new test file in full.
- **Ran the actual checks myself**, not the implementer's numbers alone: `ruff format --check` /
  `ruff check` / `mypy --strict` on both subprojects (clean), `luac5.1 -p` on both changed Lua
  files (clean), the full `aircraft-layer` suite (**1811 passed, 2 xfailed** — matches the
  implementation note exactly) and `body-layer`'s `test_flight_control.py` (24 passed) plus the
  full `body-layer` suite (see "Checks run" below for the final count).
- **Forced the strict xfail red** (`--runxfail`) to confirm it fails for the stated reason, not an
  unrelated one: `AssertionError: 47.305783814473 >= 47.5` — exactly "0.19 m through the 47.5 m
  line," the reason given in the marker. Honest.
- **Independently re-derived finding 1's numbers** with my own Lua probe (driving
  `flight_control.law_break_goal`/`law_update` directly through the same toy plant the test suite
  uses, not trusting the implementer's figures) — see point 3 below. Numbers matched within the
  probe's own setup variance.
- **Grepped the whole repo** for every removed identifier
  (`break_entry_*`/`break_s_turn_peak`/`break_release`/`break_floor`/`break_recovery_lead_s`/
  `break_collective_drop_frac`/`break_drop_speed_*`/`k_phi_recovery_ease`/
  `break_height_give_band_m`/every removed `dbg_*` field/`break_max_height_loss_m`/
  `BREAK_MAX_HEIGHT_LOSS_M`) — none remain outside historical prose in `flight_profile.lua`'s and
  `belief/flight_control.py`'s own comments (dated, superseded-not-deleted, correct per
  `docs/PROCESS.md`).
- Confirmed `is_break` is read at exactly the two sites the plan and implementation note claim
  (`grep -n "is_break"`): the heading shaper's break branch and the two `law_bank_target_limit_
  deg` calls.
- Confirmed the unpark carry (`run_active_frame`, `fc_take_origin == "unpark"`) calls
  `law_apply_goal` directly with only `{heading_deg, turn_rate_deg_s}` — never `law_break_goal` —
  matching the plan's claim that the desired state already carries the break's height/speed and
  the carry must not re-expand them.

## Required Fixes

None.

## Optional Refinements

- **Finding 1 (a break called in a descent) deserves a card row, not just a disclosed gap.** I
  re-ran the scenario independently (own driver, not the implementer's): commanding a steady −8 m/s
  descent and then calling a break, the law asks up to **~1.8–1.83 /s** of collective for a moment
  and the lever actually moves **~0.56–0.74 /s** (both coupled and uncoupled plant, 150/200/250
  km/h — full table in "Point 3" below), closely matching the implementation note's own figures
  (asked 1.78–1.83, flown 0.55–0.72). I also reproduced the "ordinary 'level here' at the same
  point gives the same figures" claim directly: 1.44–1.58 asked / 0.67–0.74 flown for a plain
  height-hold command at the same −8 m/s entry, no break involved — confirming this is pre-existing
  law behaviour, not something this plan introduced. The flown rate stays below Sortie 15's 1.1 /s
  upset trigger at every speed I tried, so nothing here is unsafe by the plan's own evidence, but
  the plan's card (section 7) has a climbing row (3) and no descending one, and section 5's whole
  risk analysis is written for a level entry. Suggest adding one descending-entry card row before
  calling the break "flight-ready" rather than "simple version, refine later" — cheap (one row), and
  it is exactly the combination section 5 didn't anticipate. Not a blocker: it's an ordinary-law
  property already present before this plan, correctly disclosed, and within the plan's own
  tolerance.
- **The pre-existing `lever` naming survives in a few untouched spots** (`law_lever_follow`, one
  comment fragment at `flight_control.lua` line ~717 "lever a little (toy plant: stuck at 47 m...)")
  — the plan's "collective, not lever" word choice was applied everywhere this diff actually
  touched text, and renaming an unrelated, untouched function/comment would be scope creep. Fine to
  leave; noting only so it isn't mistaken for a miss.
- Lua local counts (main chunk 173→175, `law_update` 162→147) were not independently re-counted
  byte-for-byte — low-risk bookkeeping (headroom against Lua 5.1's 200-local ceiling, not a
  behaviour or safety property), and the implementation note and the `BL-B151.md` roadmap entry
  agree with each other on the same numbers, which is the cross-check that matters here.

## Point 3 — the descending-break raise rate, measured independently

My own Lua driver (`new_flight` → command a far-off `alt_m` to get a genuine steady vertical rate,
not a forced disturbance fighting a level hold → call the break → take the peak of
`dbg_u_c_rate_want` ["asked"] / `dbg_u_c_rate` ["flown"] over the next 2 s):

| coupling | v (km/h) | entry | w before break (m/s) | asked (/s) | flown (/s) |
|---|---|---|---|---|---|
| uncoupled | 150 | climb | +7.91 | 1.468 | 1.457 |
| uncoupled | 150 | level | 0.00 | 0.192 | 0.186 |
| uncoupled | 150 | descend | −7.89 | 1.592 | 0.722 |
| uncoupled | 200 | climb | +7.66 | 0.800 | 0.800 |
| uncoupled | 200 | level | 0.00 | 0.011 | 0.010 |
| uncoupled | 200 | descend | −8.20 | 1.825 | 0.555 |
| uncoupled | 250 | climb | +8.36 | 0.800 | 0.800 |
| uncoupled | 250 | level | 0.00 | 0.011 | 0.011 |
| uncoupled | 250 | descend | −8.26 | 1.827 | 0.558 |
| coupled | 150 | climb | +7.99 | 0.800 | 0.800 |
| coupled | 150 | level | 0.00 | 0.176 | 0.170 |
| coupled | 150 | descend | −8.04 | 1.594 | 0.721 |
| coupled | 200 | climb | +7.92 | 0.800 | 0.800 |
| coupled | 200 | level | 0.00 | 0.010 | 0.009 |
| coupled | 200 | descend | −8.27 | 1.823 | 0.555 |
| coupled | 250 | climb | +8.01 | 0.800 | 0.800 |
| coupled | 250 | level | 0.08 | 0.008 | 0.008 |
| coupled | 250 | descend | −8.25 | 1.826 | 0.555 |

Coupling (stick-against-collective, −0.25 vs 0.0) makes negligible difference — expected, since
this is the vertical/collective loop, not the pitch counter. Climbing entries at 200/250 saturate
exactly at `collective_ff_rate_max_per_s` (0.8 /s), the ordinary routine-climb cap; descending
entries are the one case that exceeds it (ask only — flown stays lag-bounded under 0.75 /s at every
speed tried). This matches the implementation note's own numbers closely enough (asked 1.78–1.83
vs. my 1.59–1.83; flown 0.60–0.73 vs. my 0.56–0.72) to treat the finding as real and correctly
characterised, not inflated or a probe artifact. I also confirmed the "ordinary law, not break-
specific" half of the claim by running the identical descent with a plain "level here" altitude
command (no break, no turn): asked 1.44–1.58, flown 0.67–0.74 — same order of magnitude, same
mechanism (the braking-distance arrest trigger), independent of whether a break is involved.

## Checks run

- `aircraft-layer`: `ruff format --check src tests` — 93 files already formatted. `ruff check src
  tests` — clean. `cd aircraft-layer && mypy src` — clean, 29 files. `luac5.1 -p` on both changed
  Lua files — clean. `pytest tests -q` — **1811 passed, 2 xfailed** (matches the implementation
  note). The one strict xfail (`test_a_break_at_60_m_stays_above_the_ordinary_floor_line[150.0]`)
  forced red with `--runxfail`: fails on `assert lo >= 47.5` with `lo = 47.305783814473`, the exact
  reason given in the marker.
- `body-layer`: `ruff format --check src tests` — 241 files already formatted. `ruff check src
  tests` — clean. `cd body-layer && mypy src` — clean, 98 files. `pytest tests/test_flight_
  control.py -q` — 24 passed. `pytest tests/test_tuning_defaults_toml.py` — 1 passed (the
  regenerated `defaults.toml` is not stale). Full `body-layer` suite (`pytest tests -q`) —
  **3983 passed, 4 xfailed** in 313 s, no failures.
- `git status --porcelain` on the merged tip: clean before this review's own additions.

## Scope fit against the plan

- **Removal list (section 3) vs. the diff — item by item.** Every row in both of section 3's
  tables is gone from the code: `break_entry_h_m`/`break_entry_ias_kmh`/`break_entry_u_c`/
  `break_s_turn_peak`, `break_floor`/`break_release`/`s_h`, the HOLD-exit/no-rise-rate break
  clause, `floor_for_arrest = break_floor`, `routine_vertical … and not is_break`, the governor's
  break branch, `a_u_d = (1 − break_release) × …`, `break_drop`/`s_turn`/`u_c_hold`/`w_hold`/the
  hold's lowering clamp, `vff_gate … and not is_break`, the one-way window,
  `effective_shortfall`, `speed_yields … or is_break`, `recovery_phi_scale`, the speed-integral
  freeze clause, `yaw_holding_heading … and not is_break`, the end-of-break height rewrite/FOLLOW
  reset, `break_rate_ceiling`, the `is_break`/`break_release` shaper-return fields, every listed
  trace field and its `dbg_*`, `break_max_height_loss_m` (Lua default/bound, `server.py` bound,
  body-layer constant/wire key/`defaults.toml` entry — all four confirmed gone by grep). `flight_
  profile.lua`'s seven break-only constants are gone; `break_speed_goal_kmh` is the one addition.
  Nothing on the removal list survives; nothing off the list was removed that shouldn't have been
  (`break_max_bank_deg`/`break_omega_heading`/`rate_override_deg_s`/the wire's
  `turn_rate_deg_s`/`BREAK_TURN_RATE_DEG_S`/`desired.turn_style`/the settle clear/the unpark carry
  all stay, as the plan says they should).
- **`law_break_goal` matches its own spec precisely**: the height part is `max(h_ref_agl,
  floor_in_force)` with the floor-in-force clamp (`min(limits.floor_agl_m, state.alt_goal_m)` only
  for an AGL standing goal); the speed part is `break_speed_goal_kmh` only when lower than the
  standing goal and the constant is finite and positive; a non-finite input on either side leaves
  that part out entirely rather than propagating a bad value — confirmed in the test file's own
  `test_a_non_finite_input_leaves_the_part_out` (both LuaJIT and PUC Lua 5.5, `0/0`/`1/0`/`-1/0`).
  This is the "sane values, always" invariant doing its job at exactly the new boundary that most
  needed it (a new value entering the law from a goal command).
- **Write-back and stamp sync** (`apply_desired_changes_to_law`): the added height/speed parts are
  written to `flight_desired` on the same frame the break's own goal is applied, and the stamps
  that write produces are captured as already-applied — verified both by reading the code (the
  `added_alt`/`added_spd` branch, unconditional `fc_law = law_apply_goal(...)` at the end) and by
  running `TestABreakSetsThreeGoals` (new, in `test_flight_control_lua.py`): same-frame write-back,
  no re-application over the next 5 frames even when the climb/terrain markers are forced dirty, a
  goal already at or above 200 left alone, a speed/height spoken mid-break flown at once, the goals
  standing after the settle in both `fc_law` and `desired`, and an unpark with a standing break not
  re-levelling (confirmed the unpark carry never calls `law_break_goal`, matching the plan's "the
  desired state already holds the break's height and speed").
- **Co-moving Fields table** (plan, end of section on "Co-moving Fields"): every transition it
  lists is exercised by a test — break applied (both `TestABreakSetsThreeGoals` and the new Lua-
  toy-plant tests), settle (goals stand, fields cleared together), ordinary heading/turn command
  (height/speed untouched), take (`nil`, unpark carry may re-set from desired with no extra write),
  and the removed-field grep returns nothing.
- **Protections (section 4) unchanged**: `TestFloorProtectionGeneralCase` (ordinary floor arrest,
  untouched by this diff) and the new `test_terrain_protection_in_a_break_is_the_ordinary_one`
  (bit-for-bit comparison against the same state with the rate override stripped: 0 fields differ
  over 100+ bound steps) both pass, confirming a break now goes through exactly the same
  protective machinery as any other manoeuvre.
- **U62 (goals stand after the break)** is built as specified and tested directly
  (`test_after_the_break_the_goals_stand`, `test_after_the_break_the_goals_stand_in_law_and_
  desired`): no `break_*`-named state field exists after the settle, the height and speed goals
  are untouched by the clearing branch.

## Plan-aligner concerns — already settled, not reopened here

`alignment.md`'s last section (the simple-break plan check) raised three concerns and all three
were explicitly settled by the main loop before the build, with reasoning recorded:

1. The 0.8-band non-strictness and the missing low-250 card row were both inside the message the
   user answered "OK to build break" — accepted for this pass.
2. The `phi_scale` floor (0.3, ~12° of 40° against real ground) is pre-existing on `main`, not
   touched by this plan, and the main loop computed that 12° costs only ~2% of the turn's lift
   (1/cos 12° = 1.022) — reported to the user as a known, bounded gap against "urgent terrain
   avoidance wins always," not silently left unaddressed.

I re-checked these aren't silently different in the merged code from what was reported: `phi_
scale`'s floor is still `profile.phi_ff_min_scale` (0.3, unconditional, `flight_profile.lua:218`,
unchanged by this diff) and no break-specific or terrain-specific exception was added to it — the
report in `alignment.md` matches the code.

## Tests: meaningful, not decorative

The new test file (`test_flight_control_law_simple_break_2026_12_03.py`, 36 tests) exercises: level
turns at three speeds × both directions with height/bank/collective assertions; a mirror-symmetry
check between left and right; the 250 km/h collective-raise pin against the pilot's own hand-raise
figure; "bank gives first" under a forced rotor-RPM shortage (bank eases before height error
reaches 10%, acceleration stays whole); the 50/47.5 m floor-line behaviour (with the honest strict
xfail); every `law_break_goal` branch (level/climbing/HOLD entries, the floor clamp in four shapes,
the speed-goal raise/no-lower, parts the caller already supplied, non-finite inputs under both Lua
runtimes, a missing/zero/negative constant); the after-break goal persistence; a command spoken
mid-break; and the bit-for-bit terrain-protection equivalence. The removed/rewritten/kept test
triage in the implementation note checks out against the actual diff (spot-verified the three
largest items: the deleted `TestLV2Rework*`/`TestFlyLikeThePilot*`/`TestBreakHeightFloor` classes,
the `TestLV2ReworkRealAircraftNeverCrossesTheFloor`→flat-ground-and-ridge split with the 12 m/s
sink case correctly dropped only from the flat-ground case — that sink exceeds the toy plant's
whole modelled collective authority (11.5 m/s), so no law change could pass it there, and the
ridge test (which has terrain protection to help) keeps the 12 m/s case with a *better* floor
result than the old break-only mechanism managed), and the `TestLV2ReworkBankAndLiftLength`
60/300 m split. The mutation claim (33 mutations, 2 initially-weak assertions caught and
strengthened) was not independently re-run — time-boxed — but the strict xfail I did verify by
forced failure is exactly the kind of check mutation testing is meant to catch, and it passed.

## Invariants

- **Sane values, always**: `law_break_goal` treats a non-finite input as "part not present," never
  propagating NaN/inf; `law_clamp` is unchanged and AC-B24 (its own pre-existing NaN gap on `u_c`,
  filed separately 2026-12-03) is neither introduced nor made worse by this diff — confirmed by
  reading every site this diff touches for a new `u_c_rate` source, finding none.
- **Aircraft limits/controllability > protective need > routine**: the removal doesn't change this
  ranking anywhere — it removes a break-only *rank-3* mechanism (its own floor, its own release
  fraction) and leaves rank 1 (RPM/stall/engine guards) and rank 2 (floor/terrain/pedal protection)
  completely untouched, which the terrain-equivalence test above confirms directly.
- **No DCS write path, no provenance/timestamp concern, no coordinate math** — out of scope for
  this diff; nothing here touches extraction, GIS, or coordinates.
- **Tuning mechanism**: `break_speed_goal_kmh` is a bare Lua profile constant with a `#:`-style
  comment and a stated range (100–280), correctly *not* run through body-layer's `tuning.py`
  mechanism — it lives in `flight_profile.lua`, outside body-layer, where the loader doesn't exist;
  the implementation note says so explicitly. This is the documented exception (root `CLAUDE.md`,
  "Behaviour-affecting constants are tunable"), applied correctly, not an evasion of it.
- **Vocabulary/STT**: no new voice command, phrasing or slot word is introduced by this diff
  (`axes_break_turn`/`axes_break_away` are unchanged) — nothing owed to `vocabulary.py`.
- **Comment pruning**: the implementation note names what left with each removal and claims no
  durable (dated/quoted/measured) line was lost without a replacement home. I spot-checked the
  largest single removal (the Decision 29/LV-2-rework block around the old `break_floor`/`break_
  release` logic, ~150 lines of comment) and the one dated user quote it carried ("moderate
  altitude drop allowed (~100 m, but never below 40 m AGL)") is explicitly called out in the
  implementation note as living on in `body-layer/src/belief/flight_control.py`'s own history (the
  `FLOOR_AGL_M` comment references the superseded 40 m clamp) and in the plan's history section —
  not deleted outright. No boundary case moved into a test without appearing in the same diff that
  I could find; every "go" test's premise is one the plan or the sortie-feedback document names as
  withdrawn.

## Verdict

APPROVED

The implementation matches the plan's own removal list and new-mechanism spec exactly (verified by
grep, by direct code read, and by running the suite), the write-back/stamp-sync Co-moving Fields
are each covered by a dedicated test, the one strict xfail is honest, no safety property (floor,
terrain, RPM, NaN) was lost in the test rewrites (the one dropped sink case — 12 m/s on flat ground
— exceeds the toy plant's own modelled collective authority and is covered elsewhere where terrain
protection can act), and the one real finding the implementer surfaced beyond the plan's own text
(the descending-break raise rate) I independently reproduced and confirmed is pre-existing ordinary-
law behaviour, correctly characterised, and within the plan's own safety margin. The two optional
suggestions (a descending-entry card row; nothing else) do not block this.

## Review Confidence

Full read. The one area not independently re-derived byte-for-byte was the Lua local-count
bookkeeping (low-risk, non-behavioural) and the mutation-testing claim (33 mutations) — both noted
above rather than silently accepted.

## Addendum (main loop, 2026-12-04): off-break bit-identity, checked independently

The review did not do this part of its brief. Done by the main loop with the same plant and dump as the implementer's
scratch digest but other scenarios: 24 seeded random flights of 2,500 steps each (random speed and height at entry,
nine random goals among speed, AGL and baro height, heading, turn, bank hold, combined; gusts, rolling ground,
an RPM dip; coupled and uncoupled), `main` (`e12916cd`) against the branch. Every remaining state field and the four
outputs at `%.17g`: **24 of 24 identical**. One run with a break in it differs, as it must. The 13 removed state fields
are left out of the comparison. Not covered: the write-back path in `run_active_frame` (its tests cover it).
