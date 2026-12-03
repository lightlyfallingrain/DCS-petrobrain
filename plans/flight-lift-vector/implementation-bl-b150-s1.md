# Implementation: BL-B150 Stage 1 (the lever is countered, in all flight)

Petrobrain is a hobby add-on for the DCS World video game; the Mi-24P, its controls and its flight
law are simulated. Plan: `plan.md`, "BL-B150 — fast breaks", Stage 1. Stages 2-6 not started.

### Files Changed

- `aircraft-layer/dcs-export/Petrobrain/flight_control.lua` — three pure helpers
  (`law_stick_counter`, `law_raise_lag_s`, `law_lever_follow`), three states (`stick_lead`,
  `stick_trim_pending`, `u_c_lag`), the lowering bound, trace fields. The 0.1 coupling, its speed
  schedule and the drop rule are removed.
- `aircraft-layer/dcs-export/Petrobrain/flight_profile.lua` — the counter table, fade, raise lag and
  lowering bound in; five constants out.
- `aircraft-layer/tests/` — `test_flight_control_law.py`, `test_flight_control_law_s14_2026_12_01.py`,
  `test_flight_control_lua.py`.
- `aircraft-layer/CLAUDE.md` — the `flight_control` paragraph.

Comments pruned: the two replaced blocks in `flight_control.lua` and the two in
`flight_profile.lua` (they described removed code). No body-layer reader of the removed names
exists (`git grep`); the remaining hits are dated plan, review and card documents and one debugger
memory, left as history.

### Choices where the plan was open

1. **The third state is the raise still owed (`u_c_lag`, lever units), not the smoothed rate.** It is
   the same quantity (owed = lag x smoothed rate). Reason: the law asks for lever *positions* in a
   break hold and in the calibration. Measured from the lever itself, a lagged raise would be asked
   for again every step (it rings and over-counts the stick lead: mutation below). So those positions,
   the routine lever floor and the travel stop are measured from `u_c + u_c_lag`.
2. **A lowering that comes while a raise is owed takes the owed part off first,** and the lever does
   not rise meanwhile; with nothing owed it is immediate and bit-exact. Dropping the owed part
   instead would lose travel on every reversal. At most 0.4 s of delay after a hard raise.
3. **Rank 1 drops the owed raise:** the RPM ease and blade stall act at once. The engine-RPM
   schedule caps what is asked, not the owed part already granted.
4. **The late trim waits while the lever is being lowered**, then comes in with a 3 s time constant.
   So it is exactly nothing while a lowering runs; for a short lowering (0.3 in 0.4 s) 18 % of its
   trim (0.005 of stick) is in by one second. Strictly nothing for a whole second after *any*
   lowering would need a second state the plan does not have.
5. **The lowering bound drops what it cuts** (the integrator is backed out from the bounded lever),
   as the existing bound of fix 3a and the rank-1 guards do. It also holds the calibration aid
   (1.0 -> 0.8 /s at 150+): "never". That aid's raises are lagged too.
6. `stick_lead` and the pending trim are clamped at lever travel (2.0) x the table's largest entry
   (0.32 and 0.26).
7. `power_limited`, the soft power share and `collective_was_capped` still read the lever itself.
   Near the upper stop the lagged lever takes 1-2 s to count as "on its stop"; the shortfall (taken
   before the lag) sees it at once.

### Tests rewritten or changed

| test | why |
|---|---|
| `test_stick_term_is_zero_below_the_zero_breakpoint_and_capped_at_280` -> `test_stick_counter_follows_the_table_at_every_speed` | premise removed (named by the plan) |
| `test_stick_feedforward_never_pushes_away_from_the_target` -> `test_stick_counter_is_not_dropped_on_a_nose_error` | the drop rule is removed |
| `test_off_values_restore_the_earlier_law` and its digest | ran at the removed coupling's 0.3. New digest = the old law at 0, recorded from it |
| `_S12_ITEMS_3_5_OFF_LUA` | two removed constants out |
| BL-B147 golden lines | re-recorded; keys in the commit message |
| `_TRACE_S12_LABELS`, hand profiles in two files | removed field and constants out, Stage 1 off values in |
| `test_power_limited_climb_shares_the_power` (**the plan lists it as kept green**), `test_vrs_caps_still_rule_at_low_speed`, the 6 m/s cases of `test_after_a_gust_at_the_floor...` and `test_u48_a_gust...`, `test_a_ridge_seen_late...`, `test_a_ridge_on_the_roll_out...` | stick counter switched off in the test, bounds unchanged: this plant has no pitch response to the lever, so the counter only pushes the nose. Lag and bound stay on |
| `test_a_break_near_the_floor_over_flat_ground_ends_inside_u52` | counter off as above **and the bound 85 -> 95 m**: 92 m at a 6 m/s bank sink from the raise lag alone. U52 is superseded and re-measured in Stage 3 |

With the counter on, in that uncoupled plant: the power-limited climb's first dip is -3.2 m/s (bound
-3.0) and still -0.5 at 5 s (bound 0); the 6 m/s gust at the floor dips to 44.4 m (45); the late
ridge 20.8 m (22); the U52 break tops out at 111 m. With a pitch coupling of 0.1-0.29 in the plant,
some pass and some do not, with no pattern; nothing was tuned on that. No loop rings: swings decay as
before, and the new ring test (coupled plant, 250 km/h) is green. The shipped profile's other
closed-loop tests, 250 -> 150 and 150 -> 250 included, are untouched and green.

### Checked

- **Nothing else changed:** with Stage 1 at its off values the law is bit-identical (every state
  field, `%.17g`) to the old law with its coupling at 0, over five scenarios with and without plant
  coupling (speed/height/turn/break, break, hover and departure, floor gust with RPM droop and
  spool-down, calibration); 10,800 steps each way. Stage 1 on differs in all of them.
- **Mutations** (each turned tests red): owed raise kept under rank 1; bound applied over the RPM
  ease; lag at every speed; owed travel dropped on a lowering; hold measured from the lever; lead
  unclamped; trim delivered while lowering; lead missing from the output; lead missing from the
  anti-windup estimate. Two of these survived at first; the tests were strengthened.
- **Noise** (scratch script over the sortie 12a, 14 and 15a traces): the lever rate is smooth (median
  step-to-step change 0.0002-0.008 /s), so the one-sided lead leaves a median of -0.002 to -0.014 of
  standing forward stick (1st percentile -0.065). The lever was asked to fall faster than 0.8 /s on
  0-2.3 % of steps at 150 and above, breaks and protection included.

### Not tested in DCS

Everything: Card A has not been flown. Also: the counter's size in a sinking raise at 245+, the
lowering rule, and below 50 km/h (first cuts by the plan). Body pitch rate is left out of the trace:
`chore/ref-flight-telemetry` already logs it (`qb=`), unmerged. It also appends fields to the trace
call and edits the same test class, so expect a small merge.

### Notable

- A non-finite lever rate still reaches `u_c` itself, as before this stage; only the stick, the three
  states and the pedals are guarded. Pre-existing, not changed.
