# Review: BL-16 mode 1, Sortie 14 design pass (2026-12-01)

Petrobrain is a hobby add-on for the DCS World video game. Everything here is the simulated
Mi-24P's mode 1 flight-control law in that game; nothing controls real hardware.

- **Scope reviewed:** `54df7caa..ad8c8ad5` on `feature/bl16-lift-vector-law`, against `plan.md`
  "Sortie 14 design pass (2026-12-01)" through "Answers (user, 2026-12-01)" (U48 yes at 5 %,
  U49 track only, U50 yes). Also `alignment.md` (last three sections) and
  `implementation-s14-design-pass.md`, deviations included.
- **Reviewer worktree tip:** `ad8c8ad5be8faacec494ca4995c7afb0ba8ec582`, confirmed with
  `git rev-parse HEAD`.

### Review Summary

The build matches the plan. All four items and U48-U50 are present. U48 is built in `2b8d8b03`
(the `test_u48_*` tests). U49 is built in `008681b2` (`test_only_the_ground_on_the_track_counts`).
U50 is item 3 in `dc94a1d8` (`test_a_break_that_needed_floor_protection_keeps_the_collective_to_its_end`).
The accepted-items ledger script reads `implementation.md`, not this pass's log, so I checked the
decisions by hand.

**Rank order holds:**
- Limits are still applied last.
- The floor branch takes `max(a_ref_h, needed)`, so protection only raises.
- `w_tf` is slewed at the routine cap and held inside the routine band.
- `w_tf`'s target is 0 in HOLD, in a break, for a barometric goal, and with `asl_valid == false`.
- `law_terrain_rise_rate` never reads the goal.

**Off values:**
- U48 at 0 restores the pre-U48 law bit for bit (`test_u48_off_value_restores_the_law_before_it`).
- The golden re-record is keys only. I parsed all 15 lines: only `vff_rebase=false` and `w_tf=0`
  were added, and no value changed.

**Checks:**
- `luac5.1 -l -l` confirms the locals: main chunk 169/200, `law_update` 145, `law_altitude_shaper`
  73, `law_terrain_rise_rate` 23.
- The `GETGLOBAL` set is identical to the base, and there is still exactly one `SETGLOBAL`.

**Item 3:**
- The one-way window is open from the roll-in peak to the break's end.
- On the remaining paths a break can lower the collective at most at fix 3a's 0.8 /s:
  - while the hold has weight, fix 3a's clamp caps the drop;
  - on bind steps (`w_hold` 0) the ordinary candidate is bumpless, because `u_c_i` is backed out
    of `u_c` each step and the reference is raise-only;
  - the rank-1 guards still lower it.

**Mutation runs** (13 mutants against the four law test modules; the file was restored and checked
by sha256). These were caught:
- the re-base dropped on the step after the release;
- `h_ref` integrating the whole `w_ref`;
- the braking ceiling applied to the whole `w_ref`;
- the shaper damping the whole `w_ref`;
- no `Δw_tf` in `a_ref_h`;
- U48's dip applied inside a break;
- `w_tf` not capped at the band;
- the window closing at roll-out again.

Five mutants survived. They are required fixes 3 and 4 below, and optional refinement 2.

**Probing the shipped behaviour off the plan's tables found one real behaviour change the plan
never measured:** the high side after a gust at "altitude 50" (required fix 1).

### Required Fixes

1. **Escalate to the user. Item 2 (a) leaves an overshoot after a floor arrest, past the 10 %
   rule. No test looks at the high side.**
   - **Where:** `flight_control.lua:3312-3328` (the follower re-base) and
     `test_flight_control_law_s14_2026_12_01.py:242` and `:680` (the gust tests assert the lowest
     point and the end height only).
   - **Scenario:** toy plant `_S12_PLANT_LUA`, shipped profile, "altitude 50" at 200 km/h, and a
     −6 m/s sink for 6 s (the plan's own gust). Highest point after the gust:

     | law | lowest | **highest** | floor-protection edges |
     |---|---|---|---|
     | base `54df7caa` | 48.07 | 52.94 | 82 |
     | tip, shipped (U48 at 5 %) | 46.37 | **57.42** (+14.8 %, about 8 s after the gust) | 2 |
     | tip, U48 at 0 | 48.14 | **59.89** (+19.8 %) | 56 |
     | tip without (a), U48 at 5 % | 46.27 | 50.36 | 12 |

     After a −3 m/s gust the overshoots are 52.1 (shipped) and 54.2 (U48 at 0), inside 10 %. At
     "altitude 100", where the routine law acts alone, both runs are unchanged at 106.3.
   - **Mechanism:**
     - Before (a), tracking-but-dropping took a little collective off at every release. That was
       the ratchet that sagged the height, and it also damped the arrest's surplus.
     - With the re-base, the collective the arrest built up is handed to the routine law intact,
       and the aircraft keeps climbing through the set height.
     - (a) is still worth keeping. Without it, a take 0.15 under trim gives 75 protection edges in
       ten minutes against 2 with it.
   - **Why this is required:** the user's altitude rule is that a temporary miss within 10 % of
     the set AGL is acceptable and more than 10 % is a defect. Neither the plan's item 2 table nor
     the implementation log records the high side, so the user approved item 2 without seeing it.
   - **Why it is not this role's call:** the fix (how floor protection hands the collective back)
     is a design change, not a reorder.
   - **Two parts:**
     - **(i)** Add the high side to the gust scenario, as a strict `xfail` at 55 m (10 %) that
       records the gap, the same way finding 2 was carried. Do this whatever is decided.
     - **(ii)** Put the choice to the user. Either accept it for the next flight, as a watch item
       on the card ("altitude 50, after a bump: note any balloon above 55 m"; the toy plant's
       floor-arrest authority may exaggerate it), or have Architect design the hand-back from a
       floor arrest.
   - **Recommendation:** accept for the flight. It is upward, it comes from a strong gust, and it
     comes from the toy plant.

2. **Stale prose that describes the removed routine look-ahead branch as current.** These are
   prose fixes only. Each docstring or comment below states, in the present tense, behaviour that
   no longer exists:
   - **`test_flight_control_law.py:8015-8038`** (the `TestRoutineTerrainBindingDoesNotDefeatTheBrakingCeiling`
     class docstring):
     - It says the ceiling "never applies while `terrain_routine_binding` … is active", that "the
       routine branch's own gate … fires on almost every frame", and that `h_ref` "is snapped to
       `measured.h_m` every such frame". It also names `math.max(a_ref_routine_capped, a_ref_final)`.
     - All of this was removed. The scenario now exercises `w_tf` plus the ceiling on the AGL part,
       which is what catches the "ceiling on the whole `w_ref`" mutant.
     - Mark the old account as the sortie-11 history (keep its date and source), and say what the
       test guards now.
     - Consider renaming the class.
   - **`:8115-8121`**: `test_a_continuous_shallow_upslope_keeps_the_routine_branch_engaged` and its
     docstring ("keeps `terrain_routine_binding` engaged"). `saw_terrain_routine` now means
     `w_tf > 0`.
   - **`:8139`**: "because the routine branch no longer masks the shaper's own braking phase at all
     once engaged correctly" describes the sortie-11 fix as the current mechanism.
   - **`:10559-10565`** (`test_a_rise_ahead_leaves_hold_before_arrival_and_returns_after`):
     - It says "in this plant that law dips to ~72 m over the rise … Pre-existing: the routine
       look-ahead's `a_ref_h >= 0` gate … closes after one step of early climb".
     - Item 1 removed that gate and fixed that dip (`test_altitude_100_over_a_30_m_rise_stays_within_10_percent`
       now passes).
     - Update the note. Optionally assert the plan's 90 m line here now, if it holds.
   - **`:6316`**: "only `floor_binding`/`terrain_binding`/`terrain_routine_binding`/`pedal_binding`
     are" the ceiling's bypass conditions. `terrain_routine_binding` no longer exists, so mark it
     "(since removed)".
   - **`:7741`**: "for which `terrain_c_routine` degenerates to `f_eff`" is history, written in the
     present tense about a local that is gone. Mark it as removed.
   - **`flight_control.lua:2618`**: the `dbg_terrain_routine_binding` comment lost its dated source,
     "(regression test 2026-11-29, defect 1)". A dated line is a record, not commentary
     (`docs/PROCESS.md`). Restore it, with the supersession marked ("since the sortie 14 design
     pass: `w_tf > 0`").

3. **Three guards that no test defends.** Each mutant below left all four law modules green. A
   guard no test defends is a comment, not a contract.
   - **(a) U48's 0.1 cap**, `flight_control.lua:2164`. Changing `0.1` to `1.0` stayed green.
     - `test_u48_off_value_restores_the_law_before_it` compares the digests for 0.5 and 0.1, but
       in U38's "altitude 40" scenario floor protection apparently never binds with any dip
       ≥ 0.1, so both digests match whether or not the cap exists.
     - **Failure scenario:** a profile edit to 0.3 would let a sink run to 70 % of the floor
       before protection acts, and nothing would fail.
     - **Fix:** one direct step test. For example: "altitude 50", h = 44.9 m, sinking 0.5 m/s,
       dip 0.5. With the cap, `floor_binding` is true (line 45 m). Without it, it is false
       (line 25 m).
   - **(b) The re-base on terrain and pedal binding**, `flight_control.lua:3312`. Changing
     `vff_rebase = not a_ref_is_plain_shaper` to `vff_rebase = floor_binding` stayed green.
     - The plan names floor, terrain and pedal binding, but only floor is tested.
     - **Failure scenario:** terrain protection flickering over relief brings back the same
       one-way follower drift item 2 fixed for the floor.
     - **Fix:** add a terrain-binding twin of `test_the_follower_adds_nothing_across_a_bind_and_release`
       (`:318`). A pedal twin is optional.
   - **(c) The `w_tf` target's `asl_valid` gate** (`:2082`) **and the helper's
     `terrain_lookahead_enabled` gate** (`:1457`). Deleting either stayed green.
     - Both go beyond the plan. They are listed as deviation 7, finding 5's lesson.
     - Live, `run_active_frame` already drops the grid when ASL is invalid, so (c) is defence in
       depth. But the brief's "an ASL-read failure gives a `w_tf` target of 0" is stated as a
       property, and nothing holds it at the law's interface.
     - **Fix:** one `law_update` test with `measured.asl_valid = false` and a rising grid
       (`w_tf` stays 0), and one helper call with `terrain_lookahead_enabled = false` (returns 0).

4. **The NaN-ground and NaN-height guards are not tested under the interpreter that matters.**
   - **Where:** `flight_control.lua:1459` and `:1469`; tests `test_flight_control_law_s14_2026_12_01.py:448`
     and `:458`.
   - **The guards are right for Lua 5.1.** I checked under `lua5.5`, which shares 5.1's
     `math.max(NaN, 0) = NaN` (`math.max(0/0, 0.0)` prints `nan`): the helper returns 0 for every
     NaN case.
   - **But the suite runs LuaJIT,** and there `math.max(rise, 0.0)` at `:1488` swallows the NaN.
   - **The mutant:** I deleted the `ground_asl` guard and the height check. Under LuaJIT all six
     non-finite cases stay green. Under `lua5.5` the NaN-ground and NaN-height cases return `nan`.
   - **Failure scenario:** a refactor drops either guard, the suite stays green, and DCS writes a
     NaN `w_tf`. `law_clamp` passes NaN through, so it reaches `w_ref` and the collective.
   - **Fix:** run the non-finite helper cases under a PUC interpreter (`lua5.1`, or `lua5.5`, which
     is on this box) when one is on PATH, and skip with a reason otherwise. One way: a parametrised
     `_EXEC_TOOLS` override in that test.
   - Optionally, also return `rise > 0.0 and rise or 0.0`, which is NaN-safe under either
     interpreter.
   - The implementer recorded the blind spot in memory, but did not close it.

### Optional Refinements

1. **Item 2's ten-minute test lost its flicker half** (deviation 2).
   - The plan asked for "≤ 30 edges and above 49 m". The test now asserts only the height, and
     only U48's test counts edges.
   - At the scenario's own take (0.05 under trim), U48 at 0 gives 37 edges against 318 on the base.
     An edge bound of about ≤ 60 there would still catch a return of the flicker at the off value.
     Leave the 0.1 take out: it gives 498.
   - The deviation itself is honest. The plan's 14 edges came from a scenario that is not on file.
2. **`w_target + w_tf` (`flight_control.lua:2539`) is not defended by any test.** Deleting it
   stayed green.
   - With it gone, the power balance would not know about a terrain climb when out of power.
   - Worth one scenario: out of power, a level AGL goal over a rising slope. The balance should
     hold the acceleration back.
3. **The hand profile now couples off-value digests to item 1.**
   - `terrain_follow_window_s = 4.0` in `_PROFILE` means `_S12_ITEM_6_OFF_DIGEST` and
     `_S12_U38_OFF_DIGEST` are recorded with `w_tf` on.
   - A future `w_tf` change will fail "off values restore the earlier law" with a misleading
     message. Three of my `w_tf` mutants surfaced only that way.
   - Either pin the window inside those drivers, or say in the digest comment that they also guard
     `w_tf`.
   - The choice is defensible: it mirrors the M3 terrain constants, and it gives
     `TestRoutineTerrainBindingDoesNotDefeatTheBrakingCeiling` its coverage of the AGL-part ceiling.
4. **A flight card watch item from the plan's own table.**
   - The 30 m cliff at "altitude 100" peaks at 119.7 m on the tip (106.1 before). The window starts
     the climb 4 s before the cliff, over flat ground.
   - The plan shows this number but does not explain it; the plan's ">50 m rise" explanation
     covers only the 100 m row.
   - It is already approved. It is worth one line on the card ("an abrupt step or escarpment: note
     the height on the flat just before it").
5. **The projection measures "lateral" from the nose line, not the ground track** (`run_active_frame`).
   - In a crosswind crab the two differ. At 10° of crab the offset at 222 m is about 38 m, well
     inside 100 m.
   - Nothing to change now. Name the crab in the plan's "Turns" risk if it ever matters.

### Verdict

**CHANGES REQUIRED**

- Required fixes 2-4 are prose and test additions with no change to the law. The code itself is
  sound and matches the plan.
- Required fix 1 needs a user decision, plus a recording test, before DoD.

### Review Confidence

**Full read** of the Lua diff and the new and modified tests. This review also:
- re-ran `ruff format --check` and `ruff check` on `src` and `tests`, `mypy src` (strict, from
  inside the subproject) and `luac5.1 -p`, all clean;
- re-ran `.claude/scripts/fast-tests.sh aircraft-layer` (1573 passed);
- re-ran `luac5.1 -l -l` and the `GETGLOBAL` diff, and parsed the golden;
- ran the 13-mutant sweep and the gust and ten-minute probes on the toy plant.

The full suite is left to DoD. Every behaviour number here comes from the toy plant, so it shows
direction only. Nothing was flown. The card for the next flight names `feature/bl16-lift-vector-law`.

## Re-review (fix round)

Petrobrain is a hobby add-on for the DCS World video game; this is the simulated Mi-24P's
mode 1 flight-control law in that game.

- **Scope:** `c04d67b9..dabf235c` (one commit), logged under "Review fixes" in
  `implementation-s14-design-pass.md`. Worktree tip `dabf235cc00afdeaa23c385dba91fa106e9f2438`,
  confirmed with `git rev-parse HEAD`.
- **Fix 1's design decision (ii) is with the user and is not judged here.**

### The fixes

| fix | state | evidence |
|---|---|---|
| 1 (i) | **As specified.** | `test_after_a_gust_at_the_floor_the_height_does_not_balloon_past_ten_percent`: same gust as the low-side driver, shipped profile (U48 at 5 %), highest height from the gust's end to 61 s ≤ 55 m. −3 m/s passes; −6 m/s is `xfail(strict=True)` with the reason and the 57.42 / 59.89 figures. With the re-base removed (`vff_rebase = false`) it XPASSes and, being strict, fails. |
| 2 | **Done.** | Every listed site now says what it guards today, and the sortie-11 account is kept, dated and in the past tense. `dbg_terrain_routine_binding` has "(regression test 2026-11-29, defect 1)" back, matching the base's wording, with the supersession marked. The names are kept, and each docstring says so; I accept that. A rename was a "consider", not required. |
| 3 (a) | **Done, defended.** | Mutant `0.1` → `1.0`: the new test goes red. |
| 3 (b) | **Done, defended.** | Mutant `vff_rebase = floor_binding`: the terrain twin goes red. The ridge is off the track, so `w_tf` stays 0, which the test asserts. |
| 3 (c) | **Done, defended.** | ASL gate deleted: red. Helper switch deleted: red. |
| 4 | **Done, defended.** | `lua5.5` is on PATH here and the seven PUC cases run; they are not skipped. Two mutants, each with the `math.max` return restored: (1) ground guard deleted, the NaN-ground PUC case red; (2) per-point check deleted, five PUC cases red and four LuaJIT cases red. The skip-without-PUC path is the agreed shape. |
| optional 1–3 | **Done.** | The ≤ 60-edge bound is back. The balance test is red when `+ w_tf` is deleted. The digest comment is accurate. |

**The Lua change is behaviour-neutral.** The old line was `math.max(rise, 0.0)`; the new one is
`rise > 0.0 and rise or 0.0`. They give the same result for every finite and infinite `rise`:
- positive → `rise`;
- ≤ 0 → 0;
- +inf → inf;
- −inf → 0.

Under LuaJIT, NaN gives 0 either way. Under PUC Lua, NaN now gives 0 instead of NaN, which is the
point of the change.

The only other difference is the sign of zero. `rise` cannot be −0.0:
- it starts at `0.0`;
- it is otherwise `(x − y)/w` or `v·(x − y)/d`;
- in IEEE arithmetic `x − x` is +0.

So the difference cannot be reached. Every digest is unchanged.

**Nothing regressed in the round itself.** The Lua edit is the return line plus a comment, and
the rest is tests and prose. Checks:
- `ruff format --check` and `ruff check` (src and tests): pass.
- `mypy src` (strict, from inside the subproject): pass.
- `luac5.1 -p`: pass.
- `fast-tests.sh aircraft-layer`: 1586 passed, 1 xfailed.

### The ridge question: not benign. Protection is locked out while `w_tf` ramps

**Mechanism** (`flight_control.lua:2251`):
- The terrain trigger compares `clamp(a_terrain, ±alt_accel_cap)` > `clamp(a_ref_final, ±alt_accel_cap)`
  on the **unscheduled** cap, 1.0 m/s².
- `a_ref_h` carries `(w_tf − w_tf_prev)/dt`, which is the routine cap: 2.0 m/s² at 200 km/h,
  because `w_tf` slews at that cap.
- For the whole ramp, 0 → `w_hi` (8 m/s here, about 4 s), the right side is pinned at +1.0.
  Since `a_terrain` is clamped to the same +1.0, the strict `>` cannot fire.

So the implementer's reading is half right:
- **Right:** it is the strict `>` against a saturated routine side.
- **Wrong:** the routine side does not "already exceed what protection would demand". The
  comparison clamps both sides to 1.0 and hides the difference. Routine gives the reference
  2 m/s² and a band of 8 m/s. Protection would give 5 m/s² (`protective_accel_cap_mps2`) and
  12 m/s (`protective_w_cap_mps`). Routine is short, and protection cannot rise above it until
  `w_tf` stops moving.

This breaks the rank order ("protective need above the routine profile"). Protection binds again
once `w_tf` settles, so it is late, not never.

**Closed-loop toy plant** (`_S12_PLANT_LUA`, shipped profile, 200 km/h, 60 s; the ridge starts at
x = 1500 m):
- "Locked" counts steps where `dbg_terrain_w_floor`, after the protective clamp, asked for more
  acceleration than the reference got, and `terrain_binding` was false.
- A late ridge stands in for one first seen after a turn onto it: the grid reads flat until the
  ridge is `reveal` metres ahead.

| goal, slope, height, reveal | base `54df7caa` (min AGL / locked) | tip, shipped | tip, `w_tf` off (window 0) |
|---|---|---|---|
| 50 m, 0.5, 100 m, 300 m | 23.9 / 0 | **18.6 / 131** | 23.9 / 0 |
| 50 m, 0.7, 100 m, 300 m | 10.9 / 0 | **9.8 / 124** | 10.9 / 0 |
| 100 m, 0.5, 100 m, 300 m | 60.2 / 0 | 63.8 / **131** | 63.4 / 0 |
| 100 m, 0.7, 100 m, 300 m | 56.8 / 0 | 59.0 / **120** | 58.0 / 0 |
| any of the above at 400 m reveal | 0 locked | 0 locked | 0 locked |
| 8 straight-line ridges, grid to 1500 m (slope 0.3–1.0) | — | 0 locked | 0 locked |

**Reading the table:**
- In straight flight with the full grid, protection binds kilometres out, before `w_tf` starts.
  Nothing is lost there.
- The lockout needs the ridge to enter `w_tf`'s reach (about 220 m plus one grid step) on the same
  step protection first sees it. It is new in s14: the base shows 0 locked steps in every case.
- **The toy plant cannot settle how much it costs.** The collective is on its stop (1.0) in every
  locked case, so authority, not the reference, sets most of the outcome. Even so, it cost 5.3 m of
  clearance in one case.
- The DCS aircraft's authority differs, so the direction is what counts here: protection is held
  at the routine rate for about 4 s exactly when a close ridge has just appeared.

**The obvious patch is not a drop-in.** I tried one mutant: subtract the `w_tf` slew from the
trigger's right side. It restores binding in the toy plant (131 → 0 locked; the 50 m case back to
23.9 m) and is identical at 400 m reveal. But it fails three law tests:
- `TestU21RevisedGroundOnlyTerrainGate::test_flat_terrain_with_a_developed_sink_produces_no_terrain_demand`.
  A 0.5 m irregularity moves `w_tf` there, and that test's own "no bind" outcome also rests on
  the same saturation.
- The item 6/U38 and U48 off-value digests.

So the trigger's comparison needs a design decision, not a reorder.

### Required Fixes (fix round)

1. **(new, escalate) Ground avoidance is locked out while `w_tf` ramps.**
   - **Where:** `flight_control.lua:2097-2100` with `:2251-2253`.
   - **What:** as above. A late-seen ridge on the track gets the routine 2 m/s² and 8 m/s for
     about 4 s instead of protection's 5 m/s² and 12 m/s. That breaks "aircraft limits >
     protective need > routine".
   - **Why it is not a fix-round edit:** it changes how the protective trigger reads a demand
     that now holds a feed-forward term, and the naive form breaks an existing protective test.
     Send it to Architect, with the user deciding alongside fix 1 (ii). Both are about how item
     1/2's routine terms interact with protection.
   - **Whatever the design, add a late-reveal closed-loop test.** It is the only kind that shows
     this. The straight-line ridges with the 1.5 km grid never do. For example: "altitude 50",
     slope 0.5, a 100 m ridge revealed at 300 m. Assert that `terrain_binding` holds while `w_tf`
     is ramping, and that the lowest point is no worse than the base's.
   - **Recommendation:** fix before the next flight, or carry it on the card as a named risk
     ("turning low toward a ridge close ahead: protection may be about 4 s late"). It is a
     protective defect, not a comfort one.

My own miss: the first pass checked that the terrain branch only *raises* (`math.max`) and wrote
"rank order holds". It never checked that the trigger can still *fire* once `w_tf` is in
`a_ref_h`. This is recorded in reviewer memory.

### Verdict (fix round)

**CHANGES REQUIRED**
- Fixes 2–4 and the optional refinements are done, and each is defended by a test that fails
  under its mutant.
- Fix 1 (i)'s strict xfail is as specified.
- The Lua change is behaviour-neutral.
- What blocks DoD:
  - fix 1 (ii), the user's decision, still pending;
  - new required fix 1 above, which needs a design decision and should go to the user with it.

### Review Confidence (fix round)

**Full read** of the fix-round diff (`dabf235c`). In addition:
- the fix-round mutants above were run against a copy of the law, so the tree was never edited;
- the PUC cases were confirmed to run under `lua5.5`;
- the ridge probe was run on the tip, on the tip with the window at 0, and on the base `54df7caa`
  (with the base's own profile).

All numbers come from the toy plant and show direction only. Nothing was flown.
