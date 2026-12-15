# BL-B154 Stage 1: the two stick remedies together, the generator, and one defect (bench only)

Video game add-on context: Petrobrain is a hobby add-on for the DCS World flight-simulation video game. The
"aircraft" here is the toy plant of the unit tests (`aircraft-layer/tests/one_law_toy.lua`, sanity only), and the
"law" is Lua that flies the simulated Mi-24P for the player's AI copilot. Nothing here controls real hardware.

Design investigation, 2026-12-05, on `feature/bl-b154-one-law` at `438adce8`. **No committed code or constant was
changed.** Every number below is a bench run on the toy with an override of a copy of the profile, or on a scratch
copy of the law. Scripts: `plans/flight-law-one-law/bench/` (how to run them is at the end).

## Recommendation

**Neither named remedy, and no pair of them, passes every bench case. A third number does: the pitch rate gain.**
Keep the stick's bound at 1.5 /s (the pilot's own fastest) and `w_pitch` at 1.0, and lower the gain that turns a
nose-rate error into a wanted nose acceleration from 4.0 /s to **2.5 /s, for pitch only** (roll keeps 4.0 /s).
With that one change (o1), (o2), (o4) P1 to P3, (o5) at 0.7 and at 1.6, and (u) all pass. The reason, in one line:
the loop from stick to measured nose acceleration is about 0.24 s late on the toy's measured path, and a 4.0 /s
gain across 0.24 s leaves a gain margin of about 1.6, which is exactly the width of the two failures (a stick
1.6 times stronger buzzes; an unstable nose plus a slower stick diverges). `w_pitch` below 1.0 makes it worse, not
better: it slows the inner correction inside the same late loop, and at 0.6 the nose swings 12 to 14 °/s in cases
that are quiet today.

**Two more things came out of the runs, and the first one blocks card 1:**

1. **A defect in the plan's floor formula, built as written: the law can never ask for a downward acceleration.**
   On the bench a 100 m climb never levels off (457 m above the start and still climbing at 8.1 m/s after 60 s), a
   100 m descent never starts, and a hold drifts up after any upward disturbance. Cause and a one-formula fix are in
   "The floor" below. The existing bench tests did not see it because none of them reads the height.
2. **The generator's overshoot has a one-line cause and a fix that is not slower.** With it a 90° break ends 2.1°
   past its heading instead of 17.2°, and settles in 18.9 s instead of 35.3 s (closed loop, toy).

The collective's swing at the rotor line is unchanged by either named remedy. Details in the last section.

## Part 1: the two stick remedies together

Columns are `stick_rate_max` (/s) / `w_pitch` / rate gain (/s). All on the committed law. `HB@t` is a hand-back
on the nose at t seconds. `*` marks a case that does not pass. Source: `bench/table.py`.

| Case | 1.5 / 1.0 / 4.0 (committed) | 2.0 / 1.0 / 4.0 (remedy A) | 1.5 / 0.6 / 4.0 (remedy B) | 2.0 / 0.6 / 4.0 (both) | 2.0 / 0.9 / 4.0 (best pair) | 1.5 / 1.0 / 3.0 | **1.5 / 1.0 / 2.5** | 2.0 / 1.0 / 2.5 | 1.5 / 1.0 / 2.0 |
|---|---|---|---|---|---|---|---|---|---|
| **(o1)** growth 0.4 s, 0.10 s delay, 1 °/s kick: nose range | HB@4.3 s * | 0.9° | HB@3.7 s * | HB@3.5 s * | 1.0°, keeps a 1.6 °/s wobble | 0.8° | **0.8°** | 0.8° | 1.0° |
| **(o2)** the same with the collective rising: nose range | 0.9° | 0.9° | HB@6.0 s * | HB@7.4 s * | HB@18.4 s * | 0.9° | **0.9°** | 0.9° | 0.9° |
| **(o4) P1** break at 200 km/h, harsh setting: control left min, nose | 0.66, −2.9° to −1.2° | same | 0.42, −7.1° to +4.1° | 0.43, −6.8° to +3.9° | 0.66, same | 0.67 | **0.69, −2.9° to −1.3°** | same | 0.70 |
| **(o4) P2** climb at 275 km/h, harsh: control left min, nose | 0.83, −6.9° to −5.4° | same | 0.61, −8.9° to −4.2° | 0.61 | 0.82 | 0.83 | **0.83, −6.9° to −5.4°** | same | 0.84 |
| **(o4) P3** take in the hand-back state, harsh: nose max | +15.5°, no hand-back | +3.7° | +15.3° | +4.4° | +3.6° | +15.5° | **+15.6°, no hand-back** | +3.8° | +15.5° |
| **(o5) 0.7**, hold / climb: nose rate swing, last 5 s | 0.04 / 0.00 °/s | 0.04 / 0.00 | 12.35 * / 13.30 * | 12.21 * / 12.67 * | 0.25 / 0.01 | 0.02 / 0.00 | **0.01 / 0.00 °/s** | same | 0.00 / 0.00 |
| **(o5) 1.6**, hold / climb: nose rate swing, last 5 s | 2.45 * / 2.47 * °/s | 3.46 * / 3.68 * | 0.00 / 0.00 | 0.00 / 0.00 | 0.00 / 0.00 | 0.00 / 0.00 | **0.00 / 0.00 °/s** | same | 0.00 / 0.00 |
| **(u)** roll-in to 20° / 40° at 200 km/h: largest bank | 19.8° / 40.1° | same | same | same | same | 19.8° / 40.5° | 19.9° / 41.0° (pitch only: **19.8° / 40.1°**) | same | 20.4° / 42.1° |
| Recorded: measured delay path, growth 1.04 s, 5 °/s kick | ±11.1 °/s for good * | 0.05 °/s | ±13.8 °/s * | ±13.8 °/s * | 0.43 °/s | 0.02 °/s | **0.02 °/s** | 0.02 °/s | 0.01 °/s |
| Recorded: measured delay path, growth 0.65 s, 1 °/s kick | 1.34 °/s for good * | 1.34 °/s * | HB@5.9 s * | HB@7.4 s * | HB@14.2 s * | 0.66 °/s * | **0.31 °/s** | 0.31 °/s | 0.10 °/s |
| Recorded: measured delay path, growth 0.65 s, 5 °/s kick | HB@2.6 s * | HB@7.9 s * | HB@2.5 s * | HB@6.0 s * | HB@5.4 s * | HB@6.3 s * | **HB@5.6 s** * | 0.90 °/s * | 0.49 °/s |

(v) and (w) do not read any of the three numbers (the hand-back thresholds and the lift cell), so they pass on
every column. The full grid, stick bound 1.5 / 1.75 / 2.0 / 2.5 / 3.0 /s by `w_pitch` 1.0 / 0.9 / 0.8 / 0.7 / 0.6 /
0.5, is `bench/remedies_grid.lua` with no arguments: no cell of it passes (o1), (o2) and (o5) at 1.6 together.

**What the grid says about each remedy.**

- **Stick bound to 2.0 /s (remedy A)** cures (o1) and nothing else. (o5) at 1.6 gets worse with it (2.45 → 3.46
  °/s), because the bound was what limited the buzz. Bounds of 1.75 /s still fail (o1); 2.5 and 3.0 /s add nothing
  over 2.0 /s.
- **`w_pitch` down (remedy B)** cures (o5) at 1.6 from 0.9 down, and from 0.9 down it breaks (o2) (hand-back),
  from 0.8 down it breaks (o5) at 0.7 and the measured 1.04 s growth. At 0.6 the case the implementation note calls
  held ("the 0.7 end still holds") swings 12.35 °/s in this run: it does not hand back, but it does not hold.
- **Together** they do not help each other. The nearest pair, 2.0 /s with 0.9, passes (o1) with a wobble that
  keeps its size and fails (o2).
- **The binding case is the delay, not either number.** The stick's effect may be 0.78 to 1.24 of the cell
  (measured) and up to 1.6 in its first instant (the damped fit). At a gain of 4.0 /s the bench holds a true effect
  of 0.70 to 1.40 on a neutral nose and only 0.90 to 1.10 on the measured 1.04 s growth. That window is narrower
  than what Stage 0 measured, whatever the stick's bound.

**The margins of the recommended setting** (`bench/margins.lua`, measured delay path):

| | committed (4.0 /s) | recommended (2.5 /s) | 2.0 /s |
|---|---|---|---|
| True stick effect that holds, neutral nose (measured 0.78 to 1.24; damped fit 1.6) | 0.70 to 1.40 | **0.60 to 1.70** | 0.60 to 1.80 |
| The same on the measured 1.04 s growth | 0.90 to 1.10 | **0.90 to 1.60** | 0.80 to 1.70 |
| Fastest growth held after a 1 °/s kick (measured 1.04 s, inferred 0.65 s) | 0.80 s | **0.65 s** | 0.60 s |
| Fastest growth held after a 5 °/s kick | none (1.04 s fails) | **0.80 s** | 0.65 s |
| Fastest growth held on the plan's 0.10 s delay ((o1) asks 0.4 s) | 0.45 s | **0.40 s** | 0.35 s |
| A 5 °/s kick on a neutral nose: largest nose movement, quiet by | 2.1°, 2.8 s | **2.2°, 4.1 s** | 2.4°, 4.9 s |

- **What it costs:** an unasked nose rate is taken out more slowly (quiet after 4.1 s where 2.8 s; the nose moves
  0.1° further). An asked nose change is unchanged: its stick movement is set by the 8 °/s² bound, not by this gain.
- **Where it is still thin:** the harsher inferred growth (0.65 s) is held after a 1 °/s kick with no margin and
  not after a 5 °/s kick (hand-back at 5.6 s). With the stick at 2.0 /s that last case is held with a 0.9 °/s
  wobble, and P3's nose stops at +3.8° where +15.6°. P3 and a 5 °/s kick at 0.65 s are the abnormal state the user
  put out of scope ("plan how not to end up in abnormal case"); if they should be covered after all, 2.0 /s on
  top of the gain is the number that buys them. That is the user's call; the gates do not need it.
- **Why 2.5 and not 3.0 or 2.0 /s:** 3.0 leaves a 0.66 °/s wobble on the inferred growth; 2.0 is 0.8 s slower on
  disturbances for 0.05 s of growth time. Range 2 to 4 /s; **first cut, bench**.
- **Why pitch only:** roll has its own damping (2.2 to 3.3 /s, measured) and passes (u) at 4.0 /s with 0.1° to
  0.2° past the bank. With the gain shared at 2.5 /s and the generator fix of Part 2, the 20° roll-in goes 2.7°
  past (the limit is 3°). Leaving roll alone keeps it at 0.5°.
- **(o5) at 1.6 is also partly the toy.** The 1.6 comes from a fit that carries a damping of −1.2 to −1.6 /s; the
  toy has the 1.6 and no damping. With −1.4 /s put in, the committed setting's buzz is 0.14 °/s, not 2.45. So the
  buzz may never show in the air. The recommendation does not rest on that: it passes without the damping.

## The floor: a defect that blocks card 1

Plan section 3 and 1.3 give `a_u* = max(a_u*, a_need)` with `a_need = w² / (2 × height left)` when sinking and 0
otherwise. `a_need` is never negative, so **the wanted upward acceleration can never be negative**: not sinking,
0 beats any downward wish; sinking at any rate, a need of a few mm/s² beats it. The code does what the plan says
(`flight_law_one.lua`, `step_wanted`, `a_need_binds = a_need > a_u`). It is the plan that is wrong, and it breaks
"a need must be real" (root `CLAUDE.md`): a need of zero is acted on.

| Bench, 200 km/h, committed constants | Committed law | With the fix below |
|---|---|---|
| Climb 100 m | 457 m above the start at 60 s, still climbing 8.1 m/s | 100.2 m at its highest (with Part 2's generator; 110.2 m without) |
| Descend 100 m (150 m → 50 m, floor 50 m) | 0.0 m in 50 s | 100.2 m, lowest 49.8 m |
| Take at 80 m sinking 10 m/s, hold 80 m | lowest 47.5 m, then climbs away: +57 m at 20 s, still climbing 7.4 m/s | lowest 47.5 m, back at 80.6 m at 20 s |
| 90° break at 200 km/h holding height | climbs 58 m | within −2.3 m to +1.9 m |

**The fix (first cut, for a plan amendment):** the floor's need bounds the wanted acceleration from below by a
line that is "no bound" when there is no need and "the need itself" once the need is as large as a routine
level-off, with no step between:

```
a_lo = a_need − a_free × max(0, 1 − a_need / a_ref)        a_u* = max(a_u*, a_lo)
a_free = a_u_d_down_max_g × g   (existing: 0.3 g, 2.9 m/s², the most the law may ask downward)
a_ref  = alt_accel_cap_mps2     (existing: 1.0 m/s², the deceleration a routine level-off uses)
```

At `a_need` 0 the bound is −2.9 m/s² (the existing downward limit, so nothing new binds); at 1.0 m/s² it is the
need; above that it is the need, as today, up to the existing 5 m/s² cap. The floor's protection in the sinking
take is the same to the decimetre (47.5 m both ways). "Binds" (the slack table, `floor_binding`) then means
`a_lo > a_u*`. It also needs a bench test that reads the height: a climb and a descent of 100 m end within 10 %
of the change, and a hold after a 5 m/s upward kick comes back.

## Part 2: the generator's overshoot

**Cause.** `v_des = sqrt(2 × a_max × |e|)` is the speed from which a stop is possible if the full `a_max` acts at
once. The generator cannot do that, for two reasons it contains itself: its acceleration builds at `j_max`, and
its rate follows `v_des` through the lag `T_a`. For heading the gap is large: the break's `a_max` is 20 °/s² but
its jerk is 3.5 °/s³ at 200 km/h, so the deceleration it can actually reach from its top rate of 8.5 °/s is
5.5 °/s². It brakes as if it had 3.7 times what it has. Two more things follow from the same line: near the goal
the square root has an infinite slope, which a lagged follower hunts around (the swing that never ends); and
`v_max` bounds `v_des` only, so the reference's own rate reaches 10.6 °/s against a bound of 8.5 °/s. That last
one is a value outside its own bound, which "Sane values, always" does not allow.

**Fix: brake by what the generator can do.** One line changes, `v_des`; the rest of 1.2 stands.

```
a_b(v) = min(a_max, sqrt(j_max × v))                    the deceleration reachable from rate v
d(v)   = v² / (2 × a_b) + v × (2 × T_g + a_b / (2 × j_max))     the distance the generator needs to stop
v_des  = the largest v ≤ v_max with d(v) ≤ |e|          (d rises with v; 30 halvings)
T_g    = a_b(v_max) / j_max                             used in place of 1 / omega
```

- `T_g` is the generator's own time (how long its jerk needs to build its deceleration): 1.8 s height, 0.7 s
  speed, 1.0 s heading, 1.6 s break at 200 km/h. It replaces `T_a = 1 / omega`, which was a gain of today's law
  and has no meaning inside a reference that flies no aircraft. Source: derived from the row's own bounds.
- The 2 in front of `T_g` sets how the end is approached: near the goal `v_des` is `|e| / (2 × T_g)`, a plain
  exponential, damping 0.7. With 4 there is no overshoot at all and the break takes 23.8 s; with 2 it is 0.7° and
  15.4 s. **First cut**, range 1 to 4.
- `j_max` of 0 or a non-finite row moves nothing (the reference holds); the bisection needs that guard.

**Bench, the reference alone at 200 km/h** (`bench/generator.lua`):

| Change | Committed: furthest, within 2 % for good | Candidate: furthest, within 2 % for good |
|---|---|---|
| Height +100 m | 108.2 m, 25.3 s | 100.4 m, 20.0 s |
| Height +30 m | 36.5 m, 19.3 s | 30.3 m, 13.6 s |
| Speed +100 km/h | 103.3 km/h, 24.7 s | 100.1 km/h, 21.5 s |
| Heading 30° | 33.7°, 22.5 s | 30.2°, 11.1 s |
| Heading 90° | 94.0°, 32.4 s | 90.2°, 26.3 s |
| Break 90° | 104.3°, never (still 3.5 °/s at 38 s) | 90.7°, 15.4 s |
| Break 30° | 42.6°, never | 30.5°, 10.2 s |

**Closed loop on the toy** (the law with the floor fix, pitch gain 2.5 /s): a 90° break at 200 km/h ends 2.1° past
(17.2° past before) and stays within 2° from 18.9 s (35.3 s before); a 30° break 1.7° past (18.1°); a 90° heading
change 1.5° past (7.5°); a 100 m climb 100.2 m at its highest (110.2 m). The implementer's worry that a lag-aware
profile is "much slower (break 90° in about 28 s)" does not hold for this one: the reference alone first comes
within 2 % of the heading 3.2 s later than the committed one (15.4 s against 12.2 s), and in closed loop the turn
is done 16 s sooner. The whole bench gate was run again on the law with both
fixes and the recommended gain: every case passes, (u) at 20.5° and 40.2°.

**One thing this shows and does not fix:** the break row's `a_max` of 20 °/s² (the ×3.3) is a number the bank
cannot deliver (it would be 48 °/s of bank rate against the 20 °/s bound). With the candidate it is simply never
reached (largest 4.0 to 4.9 °/s²), so it does no harm; it could be retired when the plan is next amended.

## Part 3: the collective's swing at the rotor line

Seen in (o4) P3 only, from 4 s to about 12 s, while the rotor line is what bounds the raise: collective 0.74 to
1.00 (the implementation note reads its period as about 1 s; not measured again here). It ends by itself when the recovery is over (collective steady at 0.70 from
about 18 s). **Neither named remedy changes it:** 0.79 to 1.00 with the stick at 2.0 /s, 0.72 to 1.00 with
`w_pitch` 0.6. What changes is whether the nose swings with it: ±9 °/s committed, ±14 °/s with `w_pitch` 0.6,
±3 °/s with the pitch gain at 2.5 /s (collective 0.80 to 0.98). It is the rotor line's own loop: its 1.0 s
look-ahead on the rotor RPM's rate, against a toy rotor that follows the collective with a 1 s lag on a steep
slope above 0.86. With the look-ahead at 0.5 s the swing is 0.92 to 0.96. That is a property of the toy's rotor as
much as of the line, so nothing is proposed from the bench; the cards that reach the rotor line (Stages 3 and 5)
read the collective's swing there, and `t_rpm_s` (range 0.5 to 1.0 s) is the number if it shows.

## What Stage 1's continuation should change

For the implementer. Items 2 and 3 change formulas of the plan, so the plan is amended first (1.3 / section 3 for
the floor, 1.2 for the generator, 1.6 for the gain) and checked by plan-aligner.

| # | What | Old → new | Source |
|---|---|---|---|
| 1 | `one_law.k_rate_pitch` (new), read by the pitch line of `wanted_turning` | 4.0 /s (shared `k_rate`) → **2.5 /s**; range 2 to 4 | bench, this note |
| 1 | `one_law.k_rate` | 4.0 /s, **unchanged**, now roll only | |
| 1 | `one_law.stick_rate_max` | 1.5 /s, **unchanged** | the pilot's 99.9th percentile, 1.48 /s |
| 1 | `one_law.w_pitch` | 1.0, **unchanged** | |
| 2 | The floor's bound in `step_wanted` (and "binds") | `max(a_u*, a_need)` → `max(a_u*, a_lo)`, `a_lo` as above; no new constant | existing `a_u_d_down_max_g`, `alt_accel_cap_mps2` |
| 3 | `advance_reference`: `v_des`, and `T_g` in place of `row.t_a` | square root → the stop distance above | derived from each row's bounds |
| 3 | `one_law.gen_end_share` (new), the 2 in front of `T_g` | **2.0**; range 1 to 4 | first cut, bench |

Tests that follow:

- The three strict xfails come off ((o1), (o5) at 1.6 twice) and become plain passes.
- `test_o1_recorded_what_the_stick_bound_costs` stays as a record.
- New: the height tests named under "The floor"; a generator test that no change passes its goal by more than 2 %
  and that the reference's rate never passes `v_max`; (o5) also on the 1.04 s growth at 0.9 and 1.6.
- `test_a_reference_moves_as_an_s_and_a_new_goal_steps_nothing` keeps its assertions (they hold for the
  candidate: jerk 1.1 m/s³, rate 7.9 m/s, ends at 100 m).
- The bench gate (o4) is run again after the three changes, as the plan already asks before Stages 3 and 5.

Not in this list, by the user's scope note of 2026-12-05: the spoken "unable" line for a speed under 100 km/h and
`fc_law_kind` in the schema.

## How to run the bench

From the repo root, with `luajit` on the path:

```
python3 plans/flight-law-one-law/bench/table.py                      the table of Part 1
luajit plans/flight-law-one-law/bench/remedies_grid.lua              the full 5 by 6 grid, one line per case
luajit plans/flight-law-one-law/bench/margins.lua "k_rate=2.5"        the margins of one setting
luajit plans/flight-law-one-law/bench/generator.lua 2 own             the generator alone
luajit plans/flight-law-one-law/bench/collective_cycle.lua "k_rate=2.5"
```

`bench/candidate-law.diff` is the three changes as a patch against `flight_law_one.lua` at `438adce8` (floor
bound, generator, `k_rate_pitch`). To run any script on the patched law: `patch -o /tmp/law.lua
aircraft-layer/dcs-export/Petrobrain/flight_law_one.lua plans/flight-law-one-law/bench/candidate-law.diff`, then
`ONE_LAW_LUA=/tmp/law.lua luajit ... "k_rate_pitch=2.5"`. The patch is a bench sketch, not the implementation:
it reads an environment variable and has no guards.
