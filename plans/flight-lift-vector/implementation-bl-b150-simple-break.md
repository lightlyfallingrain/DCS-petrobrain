# Implementation: BL-B150 simple break

Petrobrain is a hobby add-on for the DCS World video game; the Mi-24P, its controls and its flight
law are simulated. Plan: `plan.md`, "BL-B150 — simple break (2026-12-03)", all three stages. Control
units are −1..+1 as logged. Nothing here has been flown.

### Files Changed

- `aircraft-layer/dcs-export/Petrobrain/flight_control.lua` — section 3's removals; `law_h_ref_agl`,
  `law_break_goal`; the write-back and stamp sync in `apply_desired_changes_to_law`.
- `aircraft-layer/dcs-export/Petrobrain/flight_profile.lua` — seven constants out,
  `break_speed_goal_kmh = 200` in. It changes behaviour and would be a tuning constant if a loader
  existed outside body-layer.
- `aircraft-layer/src/api/server.py`, `body-layer/src/belief/flight_control.py`,
  `body-layer/config/defaults.toml` (regenerated, rendered file read) — `break_max_height_loss_m` out.
- Tests: `test_flight_control_law.py`, `test_flight_control_law_s14_2026_12_01.py`,
  `test_flight_control_lua.py`, `test_flight_control_law_simple_break_2026_12_03.py` (new),
  body-layer `test_flight_control.py`.
- `aircraft-layer/CLAUDE.md` (the `flight_control` paragraph), `body-layer/ROADMAP/BL-B151.md`,
  implementer memory (one out, one in). The BL-B150 roadmap status is not touched.

Comments pruned: those attached to the removed code (about 320 comment lines of
`flight_control.lua`, the seven constants' blocks in `flight_profile.lua`), and short clauses naming
a break in blocks next to it. The removed limit's `#:` block carried a user quote ("moderate altitude
drop allowed (~100 m ...)"); the older break answer it belongs to is withdrawn "for now" by the plan
and stands in the plan's history.

### What is left of `is_break`

`state.rate_override_deg_s ~= nil`, read in the heading shaper's break branch and, as the local
`is_break` of `law_update`, passed to the two `law_bank_target_limit_deg` calls. Nothing else.
`grep 'break_entry_\|break_s_turn_peak\|break_release\|break_floor'` over the two Lua files: nothing.

### Off-break flight is bit-identical

Stage 1's method: a scratch script, every state field and the four outputs at `%.17g`, base recorded
on `a3f96922` (= `3835b2e5` in `aircraft-layer`) before any edit; the 13 removed fields left out on
both sides. Five scenarios: speed/height/turn/level-off/baro (coupled), rolling ground and ridges
down to "altitude 45", hover and departure, floor gust with RPM droop, spool-down and power limit,
calibration then a held bank slowing to hover. Floor protection binds on 468 steps, terrain
protection on 972, HOLD on 5991, power-limited on 859.

| scenario | steps | base, stage 1 and stage 2, LuaJIT |
|---|---|---|
| speed_height_turn | 2700 | `925f1257…` same |
| terrain_floor_speed | 3600 | `2d6bcdd4…` same |
| hover_departure | 3300 | `65ca1bac…` same |
| floor_gust_rpm_spool | 2400 | `16ea07b1…` same |
| calibration_bankhold | 3000 | `bad3bd69…` same |
| a break (must differ) | 1200 | `6e7af1ba…` → `6d1461dc…` |

Under PUC Lua 5.5 the same: five equal, the break differs. It is not a committed digest
test: it would have to be re-recorded at every later law change. The committed check is the BL-B147
golden recording: lines 0-9 (no break) changed only by the 13 removed keys, lines 10-14 are all in
the break.

### Tests

**Deleted** (premise withdrawn, as listed in section 6): `TestBreakHeightFloor` (2),
`TestLV2HeightGivesFirst` (3), `TestLV2BreakFloorIsBreakOnly` (1),
`TestLV2ReworkReleaseCollectiveOffset` (2), `TestLV2ReworkSpeedScaledDrop` (1),
`TestLV2ReworkBE7NoMarginFromEntry` (2), `TestLV2ReworkRecoveryBeforeTheFloor` (1),
`TestLV2ReworkTerrainOverride` (1), `TestLv2ReworkRollOut` (1), `TestLv2ReworkBE6BankEase` (3),
`TestLV2ReworkSinkSignalCorrection` (1), `TestFlyLikeThePilotBitIdenticalOutsideABreak` (2),
`TestFlyLikeThePilotBreakSetAndHold` (3), `test_a_break_holds_its_dropped_collective_...`,
`test_speed_integral_is_frozen_in_a_break`; s14: `test_a_break_never_steps_the_collective_down_...`,
`test_floor_protection_in_a_break_from_a_real_sink_starts_level`,
`test_a_break_that_needed_floor_protection_...` (2 cases), `test_in_a_break_w_tf_aims_at_zero`.

**In the "go" row but read differently:**

- `test_after_a_break_the_collective_goes_no_lower_and_the_arrest_completes` has no break in it: it
  starts level at collective −0.85 and tests the routine floor and the sink wall, which stay. **Kept**,
  renamed `test_from_below_the_routine_floor_...`.
- `TestLV2ReworkBE7NoMarginFromEntry.test_bank_still_reaches_the_cap_with_no_margin` (lift length near
  sec 40° at 60 m): premise stands; folded into the rewritten lift-length test as its 60 m cases.
- `TestBreakHeightFloor.test_floor_stops_applying_once_the_break_settles` asserted only that the rate
  clears at the settle; `TestBreakTurnChannel` has that.

**Rewritten:**

| test | now |
|---|---|
| `TestLV2ReworkRealAircraftNeverCrossesTheFloor` (3 tests, 5 cases) | `test_a_break_at_60_m_stays_above_the_ordinary_floor_line` at 150 (**strict xfail**, below) and 200, and `..._dips_inside_ten_percent_of_the_floor`, in the plant with speed and bank cost. The old driver moves no speed, so it would pass at 150 without testing it. The three "already sinking" cases have no break version now: floor protection is the ordinary one (`TestFloorProtectionGeneralCase`) |
| `test_a_break_near_the_floor_over_flat_ground_ends_inside_u52` | `..._ends_at_its_entry_height`, 6 and 9 m/s bank sink, within 10 %. **The 12 m/s case is out**: more sink than this plant's whole collective (11.5 m/s); it ends at 98 m of 120, lowest 95 m |
| `test_a_ridge_on_the_roll_out_...` | ordinary terrain protection: lowest 50.8 m (12 m/s) and 68.5 (9); old bounds 15 and 60, now 47.5 and 60; he returns to the entry height. Plus a new step-for-step comparison with an ordinary turn |
| `test_u48_the_line_is_under_the_floor_outside_a_break_only` | `..._and_the_same_in_a_break` |
| `test_new_goal_break_and_floor_binding_force_follow_...` | the break case through its height goal |
| `test_gate_excludes_break_...` | `..._and_stays_open_in_a_break`; capped and floored cases now really run |
| `test_heading_goal_with_a_rate_sets_both_fields` | one field |
| `TestLV2ReworkBankAndLiftLength` | 60 and 300 m |
| BL-B147 golden lines, `_TRACE_LEADING_LABELS`, hand profiles and limits | removed fields and constants out |

**Touched though not listed:** `TestBlB150Stage1LeverCountered.test_a_routine_lowering_at_250_is_bounded`
read `dbg_break_hold_w` (that read dropped, bound unchanged); the other two `TestRateOverrideClearing`
lost their assertion on a removed field, which could no longer fail; the mock `write_internal` in
`test_flight_control_lua.py` now stamps height and speed as the real one does.

**Kept as they are, green:** `TestBreakTurnChannel`, `TestLV2BreakBankRateCap`,
`TestLV2BreakShaperBandwidth`, `test_bank_target_in_a_break_is_clamped_to_the_break_bank`,
`test_not_suppressed_during_a_break_u5_reverted`, `TestUnparkCarriesAStandingBreak`,
`TestLv2ReworkAntiWindupCombinedOutput`, all of body-layer's break tests.

**New:** tests 2-6 in the new file and in `TestABreakSetsThreeGoals` (whole module), test 7 in
body-layer. The plant's bank costs lift by the plan's own figure, `G (1 − cos bank)` (2.3 m/s² at
40°); the S12 plant has no such cost, and without it the collective has nothing to do in a turn.

**Mutations:** 33, each turned a test red except two at first (the `> 0` guard on the speed constant,
speed yielding in a break); both tests were strengthened and then went red. Restored by file copy,
checksums equal.

### Measured (toy plant; a sanity model, not tuned on)

| break, 300 m, level | height | 40° rate | collective: at call, peak rate flown / asked | ends |
|---|---|---|---|---|
| 150 | −15 / +13 m | reached | 0.00, 0.22 / 0.23 per s | 9.5 s |
| 200 | −4 / +4 m | reached | 0.00, 0.09 / 0.10 | 11.1 s |
| 250 | −4 / +5 m | reached | 0.21, **0.09 / 0.10** | 13.6 s |

Left and right are mirrors. The collective is not lowered at the roll-in. Peak collective rate at 250
(test 3): **0.09 per s** (pin 0.6; the plan expected about 0.3).

### Leftover `break_max_height_loss_m`

- **User tuning file** (`PETROBRAIN_TUNING`): run with the key left in. The loader rejects that key
  alone as "unknown key" in the startup block (with an unhelpful "did you mean
  `MAX_IAS_KMH`"), the other overrides apply, nothing fails.
- **An older body-layer:** `POST /command/flight_lease` copies only the keys in its bounds table, so
  the limit is dropped and the rest of the message is used; Lua does the same
  (`apply_limits_bounds_checked` reads only `FC_LIMIT_BOUNDS`).
- **A newer body-layer with older Lua** keeps its startup default (100 m). Both sides deploy together.

### Sites not in section 3's table

- `law_terrain_follow`'s `exit_now` parameter: no caller left for it, removed.
- **The collective-step calibration** (testing aid, flag file only) aborted on a break because a break
  was not routine. It now treats a break as any turn: it does not stop for it.
- `measured_ias_kmh` was cached for the break snapshot; kept, since the trace prints it (`ias=`).
- HOLD can now be entered during a break (it needs routine flight, which a break now is).
- The trace's leading fields after `ias=` move up by five places; labels are
  unchanged.

### Choices where the plan was open

1. A part counts as "carried by the message" when the same frame's goal already has it. Two messages
   in one frame (a height, then a break) are therefore flown as both; not separable without a new rule.
2. `law_break_goal` returns a copy and is only called with a turn rate; a missing constant, 0 or a
   negative one leaves the speed part out.
3. Section 3's comparison of protections was written as a bit-for-bit step comparison rather than a
   closed-loop one.

### What the plan got wrong, or did not say

1. **A break called in a descent asks for a far larger raise than section 5's.** The height goal
   equals the height reference, so the braking-distance ceiling sets the vertical-speed reference to 0
   in one law step, and the feed-forward and the feedback answer together. Toy plant, 8 m/s descent at
   200, 250 and 280: asked 1.78 per s for a moment, flown 0.60 per s behind Stage 1's lag (0.73 at 150),
   the nose within 2.5° of where it was; about 15 m lost. The ordinary "level here" at the same point
   gives the same figures within 0.01, so it is the ordinary law, not a break rule, and
   nothing was added. Section 5 sized a level entry only, and the card has a climbing row (3) but no
   descending one. "The reference does not step" is true of the height reference only.
2. **60 m at 150 km/h: lowest 47.31 m**, 0.19 m through the 47.5 m line the test names (strict xfail,
   bound not moved); inside the user's 10 % for the floor (45 m). The ordinary 150 → 200 acceleration
   alone takes 60 m to 49.15 in this plant: most of the dip is the speed goal.
3. "Expect a few metres" holds at 200 and 250; at 150 it is about 15 m each way, again the
   acceleration. At 80 m that is 65 to 93 m (card row 4: above 50, but more than 10 % of 80).
4. Section 2's order in a slow power shortage (collective effect capped in the plant, 200 km/h): the
   acceleration share falls from 0.89 at collective 0.83 to 0.28 at 0.98, then the bank target eases by
   only about 4-6° at the stop, because the shortfall there is small (0.06-0.075 per s against the 0.05
   threshold); 17 m of 300 lost. As the plan says, not strict; also not strong. In a sharp shortage (RPM
   guard, test 4) the bank target goes to 12° on the first step.
5. After a break with a large modelled bank cost (6 and 9 m/s) the roll-out gives back 13-20 m above
   the entry height in this plant; with the plan's 2.3 m/s² it is 5-6 m.

### Checks

aircraft-layer: ruff format/check (src, tests), mypy, 1811 passed / 2 xfailed (one new, one
pre-existing); `luac5.1 -p` clean. body-layer: ruff, mypy, 753 tests touching the change. `ruff check .`
at the aircraft-layer root reports one pre-existing research file, as on the base.

Locals (`luac5.1 -p -l`): main chunk 173 → 175 of 200, `law_update` 162 → 147.
