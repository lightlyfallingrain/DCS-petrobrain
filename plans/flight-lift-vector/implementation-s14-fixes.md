# Implementation — sortie 14 fixes 1, 3a, 3b (2026-12-01)

Petrobrain is a hobby add-on for the DCS World video game; everything below is the simulated
Mi-24P's mode 1 flight-control law in that game.

Spec: `debug-2026-12-01-s14.md`. Branch `feature/bl16-lift-vector-law`, base `17336584`. Law code
was unchanged between the note's `2696a5fa` and the base, so its line numbers held. Fix 2 and 3c
not built (out of scope).

### Implementation Summary

Three changes to `aircraft-layer/dcs-export/Petrobrain/flight_control.lua`, one commit each, in
the note's order. Fixes 1 and 3a are exactly the note's shapes and flip their own tests. Fix 3b is
exactly the note's shape and does what the note says, but **its demonstration test does not flip
once 3a is also in**; see "Fix 3b" and "Decision needed" (settled since: option (a), `9eb2a04b`).

| commit | fix |
|---|---|
| `a633ca55` | 1: the braking ceiling sets `a_ref_final` |
| `d8e9dfd5` | 3a: break hold's downward collective rate bounded |
| `0fa14027` | 3b: released break ties `w_ref` to the aircraft |

### Fix 1 — the braking ceiling sets `a_ref_final`

**Change.** In `law_altitude_shaper`, when the braking-distance ceiling moves `w_ref`,
`a_ref_final = clamp((w_ceiled − state.w_ref) / dt, ±alt_accel_cap_routine)`, the way the rate
band two blocks later does. The bound is the same routine cap the ceiling is built from.

**Tests.** `test_descent_at_100_kmh_feeds_forward_the_way_the_reference_brakes` flips green;
xfail removed.

**Measured (toy plant, descent 300 → 100, `_S12_PLANT_LUA`).** Identical to the note's table:

| IAS km/h | wrong-sign s before → after | lowest m before → after | note's "fix shape" |
|---|---|---|---|
| 60 | 1.17 → 0 | 94.5 → 96.8 | 96.8 |
| 80 | 3.83 → 0 | 89.6 → 97.1 | 97.1 |
| 100 | 2.40 → 0 | 91.6 → 96.9 | 96.9 |
| 130 | 0.80 → 0 | 94.3 → 96.8 | 96.8 |
| 150 | 0 → 0 | 95.4 → 96.9 | 96.9 |
| 220 | 0 → 0 | 97.5 → 97.5 (identical) | 97.5 |

Peak sink at 100 km/h 8.83 → 8.25 m/s (note: 8.83 → 8.25).

**Digests re-recorded: four, not three.** `_S12_ITEMS_3_5_OFF_DIGEST`, `_S12_ITEM_4_OFF_DIGEST`,
`_S12_ITEM_6_OFF_DIGEST` as the note said, **and `_S12_U38_OFF_DIGEST`**, which the note said
would not change. It does: computed directly, `d7156efb…` on the base law vs `231fda9e…` with
fix 1. The note's scratch run could not have seen it, because
`TestS12TerrainFollowTenPercentRule::test_off_values_restore_the_earlier_law` asserts item 6's
digest first and stops there. The U38 scenario follows 0–3 m bumps at 200 km/h, where the ceiling
binds at small errors; legitimate, same mechanism. Summary: highest point 50.56 → 50.33 m,
smallest `w_ref` −0.140 → −0.101, lowest collective −0.0050 → −0.0031; lowest point (38.25 m),
highest collective (0.235) and largest `w_ref` (2.33) identical. The "each switch on changes its digest" halves of all three tests still
pass against the new digests.

Also seen: fix 1 moves the 90° break scenario slightly (lowest 183.1 → 182.4 m), because
`a_ref_is_plain_shaper` does not exclude a break, so the ceiling acts in a released break too.

### Fix 3a — break hold's downward collective rate bounded

**Change.** In `law_update`, straight after `u_c_rate_nominal = (u_c_candidate − state.u_c) / dt`:
while `w_hold > 0`, the nominal rate is no lower than `−collective_ff_rate_max_per_s`. Bound's
source, per the note: the profile's existing 0.8 /s, the fastest feed-forward lever movement it
names. The pilot's fastest measured drop was 1.1 /s (sortie 9). Downward only. Bind frames
(`w_hold` 0) and every raise are untouched. A bounded negative nominal adds no shortfall.

**Tests.** `test_a_break_never_steps_the_collective_down_faster_than_a_lever_moves` flips green;
xfail removed.

**Measured (90° break, `_S14_BREAK`).** Largest drop 7.04 → 0.80 /s (note: 7.0 → 0.8). Highest
collective in the break 0.891 → 0.889, so 3a alone barely moves it, as the note implies. No
digest changes.

### Fix 3b — released break ties `w_ref` to the aircraft

**Change.** New branch in the governor block of `law_altitude_shaper`, between the two existing
ones: `elseif is_break and not floor_binding and not terrain_binding`. It uses the governor's own
form and constant, `w_ref ≤ max(measured w + w_ref_lead_max_mps, 0)`. Bind frames untouched.

**Measured (90° break), cumulative:**

| law | `w_ref` at a bind (any sink) | at a bind sinking > 2 m/s | highest `u_c` in break | lowest m |
|---|---|---|---|---|
| base `17336584` | 12.0 | 12.0 | 0.891 | 183.1 |
| + fix 1 | 12.0 | 12.0 | 0.891 | 182.4 |
| + fix 3a | 12.0 | 12.0 | 0.889 | 182.1 |
| + fix 3b (shipped) | **1.21** | **0.033** | 0.628 | 194.7 |
| 3b alone on base (scratch) | 0.035 | 0.035 | 0.832 | 189.1 |

The note's numbers (`w_ref` at bind 12.0 → 0.03; highest collective 0.89 → 0.63 with 3a; lowest
183 → 189 m) all reproduce.

**Why the demonstration test does not flip.** With 3a in, the collective after each release
comes down at 0.8 /s instead of stepping, so by t ≈ 15 s the aircraft is nearly level. Floor
protection releases at t = 15.07 s, sinking 0.95 m/s. The governor form sets
`w_ref = max(−0.95 + 2.0, 0) = 1.05`, and the floor re-binds 0.17 s later, sinking 0.79 m/s, with
`w_ref` 1.21. That is inside the governor's deliberate 2 m/s lead, not a wound reference. But
the test's threshold (0.5, "level flight plus one step") assumes every bind comes from a deep
sink. 3b alone never produces that near-level re-bind, which is why the note's scratch run saw
0.03.

**What I did, without changing the assertion.** `test_floor_protection_in_a_break_starts_from_
the_sink_not_a_wound_reference` stays `xfail(strict=True)`, with the reason rewritten to say the
above. I added `test_floor_protection_in_a_break_from_a_real_sink_starts_level`: the same scenario,
but counting only binds that catch the aircraft sinking faster than `PROFILE.w_ref_lead_max_mps`,
which is the s14c shape (9.2 m/s). It is red on fixes 1+3a (12.0) and green with 3b (0.033).

*Superseded:* `9eb2a04b` dropped the xfail test (option (a) below), and the s14 fix-2 follow-ups
(`implementation-s14-fix2.md`) tightened the added test to option (a)'s every-bind form, with at
least one deep bind required.

### Decision needed (orchestrator) — settled: option (a), `9eb2a04b`

For the xfail above, pick one:

- **(a) Keep the shape, amend the test**: assert `w_ref_at_bind ≤ max(w_before + lead, 0) + 0.5`,
  or delete it in favour of the added deep-sink test. My recommendation: the 1.2 m/s case is the
  governor working as designed, and the user-visible defect (s14c's +6.2 while sinking 9.2) is
  gone.
- **(b) Keep the test, change the shape** to `w_ref ≤ max(measured w, 0)` (no lead) in a released
  break. That departs from the note's "same form and same constant", so it is not mine to make.

### Files Changed

- `aircraft-layer/dcs-export/Petrobrain/flight_control.lua`: fixes 1, 3a and 3b, each with a
  short dated comment naming the note and the bound's source.
- `aircraft-layer/tests/test_flight_control_law.py`: four off-switch digests re-recorded (fix 1),
  with comments saying why.
- `aircraft-layer/tests/test_flight_control_law_s14_2026_12_01.py`: three xfail markers handled
  (two removed; 3b's reason rewritten), one test added.

### Tests Added

- `test_floor_protection_in_a_break_from_a_real_sink_starts_level`: fix 3b on binds deeper than
  the governor's lead. Red 12.0 on fixes 1+3a; green 0.033 with 3b.

### Checks (aircraft-layer, after each commit)

- ruff format --check: pass (92 files)
- ruff check src tests: pass
- mypy src (strict, from `aircraft-layer/`): pass (29 files)
- luac5.1 -p, every `dcs-export/*.lua` and `dcs-export/Petrobrain/*.lua`: pass
- pytest tests -q -n auto: final 1608 passed, 3 xfailed. The xfails: review-2026-12-01 finding 2
  (already on the branch), s14 cause 2 (fix 2, not built), and s14 3b's original demonstration
  (above). Since: 2 xfailed after `9eb2a04b` dropped 3b's demonstration, 1 after fix 2 (U46,
  `implementation-s14-fix2.md`); review-2026-12-01 finding 2 is the one left.

### Lua locals (`luac5.1 -l -l`)

| function | base | after |
|---|---|---|
| main chunk | 168 | 168 (of 200) |
| `law_update` | 141 | 141 |
| `law_altitude_shaper` | 68 | 69 (fix 1's `w_ceiled`) |

### Notable Discoveries

- **A digest test that asserts several digests in sequence stops at the first one that fails.**
  A scratch "which digests change" run therefore reports only the first. Compute each digest
  directly.
- **Each demonstration test was confirmed against its own fix alone. Stacked, 3b's did not
  hold**, because 3a changes the state the next bind starts from. The whole-plan interaction check
  (AGENTS.md, plan-aligner) has a code-level analogue: measure fixes together, not only one at a
  time.
- Fix 3b's new branch sits before `collective_was_floored`, as specified. So in a released break
  the floored lower bound (`w_ref ≥ w − lead`) no longer applies. *Corrected by the review
  (`review-2026-12-01-s14-fixes.md`, note 1):* the reason first given here, "the collective held
  well off its stop", is false — entered from the routine floor the hold is −0.5 − 0.55, clamped
  to −1, the bottom stop. It is harmless for another reason: a reference below a sinking aircraft
  carries `h_ref` to the goal first and brakes on its own before the next bind (toy plant: bind
  `a_u_d` 3.3 m/s² without the bound, 1.5 with it). The 3b code comment now says so.
- No comments pruned. The two dated blocks next to fix 1 were left intact, since they carry dates
  and measurements.
- No new behaviour constants. The bounds reuse `collective_ff_rate_max_per_s`,
  `w_ref_lead_max_mps` and `alt_accel_cap_routine`.
