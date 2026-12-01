# Review 2026-12-01 — mode 1, the complete flight-control law (BL-16)

Petrobrain is a hobby add-on for the DCS World video game. Everything here is the simulated
Mi-24P in that game.

Reviewed: `feature/bl16-lift-vector-law` at `6dfd8fc6`. Scope is the whole law as it stands
(`law_update` and its helpers, the take, the output stage, the two pedal learners), not only
the sortie-12 batch.

## Verdict

**CHANGES REQUIRED** — three small fixes before the sortie (findings 1a, 4, 5), and one user
answer (finding 1b). Findings 2 and 3 are real but larger; they can be flown as known gaps if
the main loop prefers.

## For the product owner — the five that matter

1. **A possible cause of the unexplained descent to 40 m (BL-B148).** Petrovich keeps a
   belief about where the right pedal stops. That belief can drift downward when no stop was
   reached (shown: 0.68 → 0.40 from steady pedal alone). Once it is low enough he thinks
   the pedal is "at the stop" in ordinary cruise, refuses to add collective, and lets the
   aircraft sink until 55 m AGL, where floor protection takes over. In the toy model that
   reproduces "500 → 300 ended near 50 m". I cannot prove this is what happened on sortie 13:
   there are no logs. **One question for you is below (1b).**
2. **Terrain following does not climb early any more.** At "altitude 100" and 200 km/h, a
   30 m rise takes him to 73–79 m AGL (21–27 % low) before he recovers; your rule is 10 %.
   Ground avoidance at 50 m is intact, so this is a comfort and spec gap, not a ground risk.
   **The M3 flight that passed was flown before the change that switched the early climb off.**
3. **Speed changes: the nose is driven by the wrong signal.** The nose follows how fast the
   speed reference's acceleration is *changing*, not the acceleration itself. Result: full
   nose-up at the first instant of 250 → 150, and for the last ~40 km/h the nose is told to
   do the opposite of what the speed reference is doing. In the toy model the nose makes two
   humps and the speed stalls for 3 s mid-way. This is probably what remains of "pitch
   oscillation on speed changes".
4. **A failed sea-level altitude reading during level terrain-hold would command a
   full-power climb.** Unlikely in DCS, cheap to guard.
5. **Holding an altitude at or below 50 m, floor protection switches on and off all the
   time** (half of all steps) with nothing to protect against. He stays within 3 m, so it is
   inside your tolerance, but protection is firing with no real need.

Your numbers hold in the toy model. In my runs a 500 → 300 descent peaks at 8.1–8.6 m/s
of sink, keeps the lever at or above 25 % and levels 2–7 m low. The batch's own tests
(all passing) cover 300 → 100 within 10 m, the 8 m/s climb, and a calm goal reversal. No
protective branch pulls the aircraft down any more (sortie-12 cause A is closed).

## How the vertical channel decides, as coded

```mermaid
flowchart TD
  G["altitude goal (AGL, floored at F_eff)"] --> SH["routine shaper<br/>a_ref_h, capped 1-2 m/s²"]
  SH --> F{"sinking, and height above<br/>the floor < stopping distance?"}
  F -- yes --> FB["FLOOR protection<br/>REPLACES the demand (≤ 5 m/s²)<br/>finding 6"]
  F -- no --> T
  FB --> T{"ground ahead needs more<br/>than the current demand?"}
  T -- yes --> TB["TERRAIN protection<br/>raises only (max)"]
  T -- no --> R
  TB --> R{"routine look-ahead:<br/>shaper not braking,<br/>not in HOLD?"}
  R -- yes --> RB["routine following<br/>raises, comfort cap<br/>finding 2: closes after one step"]
  R -- no --> P
  RB --> P{"pedal near believed stop,<br/>shaper wants up,<br/>above F_eff + 5 m,<br/>no floor/terrain binding?"}
  P -- yes --> PB["PEDAL EASE<br/>LOWERS demand to -0.5 m/s²<br/>reference follows the aircraft down<br/>finding 1: any speed, belief can be wrong"]
  P -- no --> W
  PB --> W["integrate w_ref"]
  W --> B["routine only: braking ceiling,<br/>rate band ±8 m/s (slower near floor)"]
  B --> V["VRS cap below 50 km/h IAS<br/>power governor (never below level)"]
  V --> AU["a_u_d = goal accel + rate error + height error<br/>+ sink wall, clamped -0.3 g … +1 g"]
  AU --> C["collective rate"]
  C --> BR["break: set-and-hold blend<br/>routine: lever floor 25 %"]
  BR --> L["LIMITS, always last:<br/>rotor-RPM ease (lowers, any state)<br/>blade stall, engine spool-up cap, travel stop"]
```

Rank as coded: aircraft limits act last on the collective rate, so nothing overrides them.
Protection (floor, terrain) can only raise, with one cosmetic exception (finding 6). The one
branch that can lower a demand is the pedal ease, which is controllability, rank 1 by your
order. It is right when the pedal really is at its stop and wrong when the belief is wrong.

## Findings, in sane-values order

### 1. Pedal-ceiling belief can walk down; the pedal ease then blocks collective at any speed

**Class: 1a DEFECT (clear-cut) · 1b DESIGN QUESTION.** Rank: controllability.

- `flight_control.lua:5530-5547` (`pedal_ceiling_gate`), `5555-5569` (`learn_pedal_ceiling`).
  The gate opens when the measured pedal is within `pedal_ceiling_margin` (0.05) of the
  believed ceiling and the write has been steady for 1 s. It never checks that the pedal
  failed to follow its command, which is the only evidence of a stop.
- `flight_control.lua:2200-2211` (the ease, `pedal_binding`), `2483-2486` (`h_ref` follows
  measured), `3737-3743` (`t_y` clamped at the believed ceiling).

What happens: any steady pedal just under the belief pulls the belief down to it. Measured in
the real module with a plant that has **no stop at all**: pedal held 30 s each at 0.64, 0.60,
… 0.40 → belief 0.640, 0.600, … 0.400 (lower bound 0.3). The ease itself holds the pedal at
"belief − 0.05", which is exactly the gate's threshold, so it can feed the drift (inference,
not run). The belief lasts until mission stop or body-layer reset, across takes.

Scenario, current law, toy plant with yaw (cruise needs ~0.4 right pedal at 250 km/h):

| believed ceiling | descent 500 → 300 at 250 km/h |
|---|---|
| 0.678 (shipped) | levels at 297.5 m |
| 0.40 | not arrested: 117 m after 120 s, still sinking |
| 0.35 | 49.6 m AGL, caught by floor protection |

At 200 km/h (cruise pedal 0.30 in the plant) the same beliefs did not stop the arrest. So it needs a
low belief *and* a cruise pedal near it. Sortie 9 has you at 0.26–0.35 right pedal at
207–241 km/h with collective up.

The low belief also takes right pedal away (`t_y` clamp), against the F-addendum: *"Full right
pedal is often needed and must be available to Petrovich."*

**BL-B148:** this is a mechanism in the current law that gives a non-arrested descent ending
near 50 m, and it depends on state learnt in that session, which fits "single occurrence, could
not reproduce". It is a candidate, not a diagnosis. If it happens again, the status line's
`fc_pedal_ceiling_positive` and the trace's `pedal_binding` decide it in one look.

- **1a, fix shape:** the ceiling learner needs evidence of a pin: learn only when the law's
  intended pedal exceeds the measured pedal by more than `write_bias_settle_band` (commanded
  more than he got). Until then the belief stays at the seed. Demonstration:
  `test_a_steady_unpinned_pedal_does_not_walk_the_believed_ceiling_down`.
- **1b, question for the user:** *Above about 60 km/h, can the right pedal ever really be at
  its stop?* If not, the collective ease should only act below `pedal_recovery_speed_kmh`
  (60). **Recommendation: yes, gate it to low speed.** Your own description of the case is a
  slow-flight one (*"no significant climb before sufficient (50-60 km/h) forward speed"*), and
  at cruise a "pedal at the stop" reading is far more likely a wrong belief than a real stop.
  It also keeps the ease out of right breaks (note N5).

### 2. Routine terrain following: the early climb closes after one step

**Class: DEFECT (needs a small design pass, no user decision).** Rank: routine; protection is intact.

- `flight_control.lua:2179` — `if w_floor_routine ~= nil and a_ref_h >= 0.0 and not tf_hold`.

In level flight at the goal the shaper is at rest (`a_ref_h` = 0), the look-ahead raises
`w_ref`, and on the next step `a_ref_h = −2ζω·w_ref` is negative, so the gate closes. The
aircraft then climbs only from the height error, which gives a steady sag of about
`k_vs_error / k_alt_error` = 6 s × the ground's rise rate.

Measured, "altitude 100", 200 km/h, 30 m rise:

| slope | lowest AGL |
|---|---|
| 30 m over 300 m (10 %) | 72.9 m |
| 30 m over 600 m (5 %) | 78.9 m |
| 30 m over 1200 m (2.5 %) | 89.1 m |

Routine following bound for 10 steps in each 90 s run. The user's rule is a 10 % temporary
deviation. Below ~60 m the protective look-ahead (clearance 50 m) takes over, so he does not
reach the ground this way.

**The M3 pass does not cover this law.** M3 PASS was recorded at 22:12 on 2026-11-30
(`6f77c712`); the gate was added at 22:26 (`8014631a`, the sortie-11 overshoot fix). The
early climb that passed has been off since, and unflown.

Fix shape: the gate exists because the look-ahead's formula turns a *goal* deficit into a
terrain demand (a point 1 s ahead must be reached at goal height within `terrain_tau_min_s`).
Compute the routine demand from the terrain's rise alone (`t − ground beneath now`, over the
same `tau`) and add it to the shaper as a rate, so a goal can never read as terrain and no
gate on `a_ref_h` is needed. Red test ready:
`test_altitude_100_over_a_30_m_rise_stays_within_10_percent`.

### 3. The nose feed-forward reads the reference's jerk, not its acceleration

**Class: DEFECT against plan section C (`a_f,d = dV_ref + …`); one-line fix, but it changes a
manoeuvre the user passed.** Rank: routine, pitch channel.

- `flight_control.lua:2903-2905` — `a_f_goal_s` slews toward `a_ref_v`.
- `flight_control.lua:2584-2596` — `a_ref_v` is the rate of change of `dv_ref`; `dv_ref` is
  the speed reference's acceleration.

The plan's own finding 4 (sortie-12 batch) names this and only keeps the two scaled together.
Measured, 250 → 150 km/h at body-layer's `max_accel_mps2` 2.0:

- t = 0–6 s: feed-forward −1.9, reference −2.0 (they agree, by coincidence of the two caps);
- t = 7.5–12 s: feed-forward runs −1.5 → 0 → +0.4 while the reference still decelerates
  at 2.0 to 1.6. For 6.2 s the two have opposite signs;
- nose: +13.8° at 4.5 s, −1.5° at 10.5 s, +6.4° at 15 s. IAS sits at 188.8 for 3 s.

With the feed-forward on `dv_ref` (scratch copy, not committed): one hump, IAS within 9 km/h
of the reference all the way, no sign conflict. Peak nose-up 14.6° against 13.8°.

Fix shape: slew `a_f_goal_s` toward `next_state.dv_ref`. Then re-run the item 3 and item 5
tests; `dv_ref` already ramps at 1.9 m/s³, close to the 1.5 m/s³ nose-up limit, so the onset
should hold. If those tests need more than a retouch, fly it as is and tell the pilot
(card block E). Demonstration: `test_the_nose_feed_forward_never_opposes_the_speed_reference`.

### 4. The rate band writes a raw `error / dt` as the goal acceleration

**Class: DEFECT (clear-cut, small).** Rank: sane values.

- `flight_control.lua:2318-2322` — `a_ref_final = (w_band − state.w_ref) / dt`.

When `w_ref` starts outside the band the result is unbounded: a take while sinking 12 m/s
gives `a_u_goal_s` = +120 m/s² at a 33 ms step (about 570 at a 7 ms first step, computed). It happens at a take outside
±8 m/s, at the end of a break, and when protection hands back. `a_u_d`'s clamp (+1 g) limits
the damage to one step: a +0.05 collective blip from the lift feed-forward and a pedal blip.
Root `CLAUDE.md` names a raw `error / dt` as a defect wherever it sits.

Fix shape: clamp that `a_ref_final` to ±`alt_accel_cap_routine` (the reference may still snap).
Demonstration: `test_a_take_in_a_fast_descent_gives_a_sane_goal_acceleration`.

### 5. HOLD ignores `asl_valid`

**Class: DEFECT (clear-cut, low likelihood, large effect).** Rank: sane values.

- `flight_control.lua:1474-1488` (`law_terrain_follow`), `4392-4394` (`read_measured`: a failed
  ASL read sets `asl_valid = false` and `asl_m = h_m`).

The fallback value is finite, so HOLD's finite checks pass. The datum offset becomes minus the
ground elevation. Measured over ground at 300 m ASL: `tf_offset` −300, `a_u_d` +1 g, collective
0.6 after one second and on its stop within five, 12 m/s climb, `h_ref` 394 m. A single bad frame is a blip; a read
that stays failed is a runaway climb. Upward, so no ground risk.

Fix shape: `law_terrain_follow` leaves HOLD, and the entry test refuses, when
`measured.asl_valid == false`. (`test_non_finite_asl_leaves_hold` covers NaN only.)
Demonstration: `test_a_failed_asl_read_in_hold_does_not_command_a_climb`.

### 6. Floor protection fires with no real need at a goal at or below the floor

**Class: DEFECT (low) for the trigger · NOTE for replace-vs-max.** Rank: protective.

- `flight_control.lua:2076` — `floor_binding = sink_now > 0.0 and (h_m − floor) < stopping`.

Below the floor any sink at all binds, 1 mm/s included. Holding "altitude 50" or "altitude 30":
`floor_binding` on 49–59 % of steps for ten minutes, 500–1800 toggles. While it is on, routine
flight is off: no rate band, no lever floor, no HOLD, and the speed yields to any shortfall.
The height sags to 47 m in the first minute, is back at 50 by the third, and then holds.
Inside the 10 % line, so not a blocker.

**Adjudication of the implementer's open item (replace instead of max):** make it `max`, since
a protective branch should only raise, and it is one line. But it is not what causes the
creep: with `max` in a scratch copy the minute-by-minute heights are the same. The cause is the
trigger. Fix shape: require an established sink (a small threshold, e.g. 0.5 m/s) before the
floor binds at or below the floor.

### 7. Non-finite values can still reach an axis

**Class: DEFECT (clear-cut, small; by reading, not run).** Rank: sane values.

- `flight_control.lua:4348-4350` — a NaN pitch passes (`bank_valid` exists, no `pitch_valid`).
- `4378-4384` — `w_mps` and `h_m` are checked for NaN only; ±inf passes.
- `4296-4322` — `law_clamp` returns NaN for NaN, so `write_outputs` would hand it to
  `LoSetCommand`, and `t_p` would stay NaN for the rest of the take.

Fix shape: `law_is_finite` at those three reads, and in `write_outputs` hold the previous value
for a non-finite target.

### Design questions

- **Q1 (finding 1b)** — pedal ease only below 60 km/h? Recommended: yes.
- **Q2 — the sink limit jumps from 8 to 4 m/s at exactly 50 km/h IAS**
  (`flight_control.lua:2366-2375`). At 51 km/h he may sink 8 m/s; at 49 the reference snaps to
  4. *Should the limit ramp, say 4 m/s at 50 km/h to 8 m/s at about 80?* Recommended: yes, a
  ramp. Your sortie-8 words set the upper end (*"80 km/h is not hover speed, not vortex ring
  territory yet either"*). By my estimate an 8 m/s sink at 50–55 km/h is close to vortex-ring
  conditions; you know the aircraft better.

### Notes

- **N1 — rotor-RPM ease** (`3256-3261`): below 88 % rotor RPM the collective goes down at
  0.3/s in every state, floor protection included, with no lower bound. That is the stated
  order (limits first). It rests on one gauge argument.
- **N2 — a law step can be up to 2 s long** (`5887-5890`, `DT_CAP`). After a DCS stutter every
  integrator takes one large Euler step. A cap near 0.2 s would be saner.
- **N3 — `a_r_d` is not limited to what the clamped bank can give** (`2994-2996`). The
  heading-track term can raise it without bound, so `n_d` and the lift feed-forward over-read.
  Small (`k_lift_ff` 0.05).
- **N4 — floor approach margin.** `floor_approach_cap_frac` 0.9 leaves the floor trigger 5 %
  of sink in hand. In DCS (lag of ~2 s) expect floor protection to fire near the end of a
  descent to a goal within ~15 m of the floor. Safe side; 0.5 is the fallback value if it
  feels abrupt.
- **N5 — the pedal ease in a right break** (inference, not run): `turn_coord_pedal` scales
  with `r_d` and counts toward the near-stop test. If it trips, the break's held collective
  is switched off (`w_hold` = 0). Q1's answer removes this.
- **N6 — HOLD's datum is the ground at entry** (implementer's item 6). Relief between 10 % and
  20 % peak-to-trough can cycle HOLD and FOLLOW where a mean datum would hold. Watch on block H.
- **N7 — leaving HOLD is a ~10 m step at the full cap** (item 5): at cruise speed
  `a_u_goal_s` has no jerk ramp. Watch.
- **N8 — speeds in wind.** λ comes from ground speed, the commanded speed is IAS above the
  blend. With a strong headwind near 80–100 km/h the blend mixes the two. As designed (U12).
- **N9 — Lua 5.1.** `law_update` has 141 locals (limit 200, the project's own stop line 150),
  `run_active_frame` 38 upvalues (limit 60). No law helper is read as a global. `luac5.1 -p`
  passes on every file.

## The implementer's open items, adjudicated

| item | ruling |
|---|---|
| floor branch replaces `a_ref_final` | make it `max`; not the cause of the creep (finding 6) |
| 1. goal at the floor creeps ~2 m | accepted for this sortie: bounded at 3 m, recovers; fix the trigger |
| 2. 250 → 150 not red on the old law; target peak +2° | explained by finding 3 |
| 3. 150 → 250 differs by 1.28°, not ≤ 1 | accepted |
| 4. 30 m rise dips to ~72 m | **not acceptable as a spec** — finding 2 |
| 5. leaving HOLD steps `a_u_d` like a 10 m command | accepted, watch (N7) |
| 6. HOLD datum on a crest or dip | accepted, watch (N6) |
| 7. chatter at "altitude 40" | same as finding 6 |
| deviation 1, band clamp keeps the reference consistent | right idea, but it is the raw `error/dt` of finding 4 |
| deviations 2, 3, 4, 5, 7, 9, 10, 11, 12 | accepted |
| deviation 6, a forced speed-up is never scaled | accepted; correct rank |
| deviation 8, HOLD wiring | accepted, plus the `asl_valid` guard (finding 5) |

U34–U41 were checked by hand against `implementation-s12-design-batch.md` and the shipped
profile; all are built. `accepted-items-ledger.sh` reads only `implementation.md`, so it
cannot ledger this plan.

## Tests

410 tests pass in the two law files. What they do not prove:

- **The pedal learner is tested for learning a pin, never for not learning without one.**
  That is the missing half that finding 1 walked through.
- **`test_a_rise_ahead_leaves_hold_…` asserts "same as with the rule off"**, not the 10 % rule.
  It proves the code does what the code does.
- **The S12 plant runs `max_accel_mps2` = 1.0; body-layer ships 2.0.** Every speed-change test
  in the batch flies half the shipped reference acceleration.
- No test has the ceiling learner, the engine spool-up cap or the rotor-RPM ease inside a
  closed loop with the vertical channel.
- No test for `asl_valid = false`, or for a take outside the rate band.

Added by this review, in `aircraft-layer/tests/test_flight_control_law_review_2026_12_01.py`:
six demonstration tests, each `xfail` (five strict), each shown red with `--runxfail`. No law
code changed.

## Flight risks for the next sortie, by manoeuvre

**Superseded for the law at `cb8375b0`** by the table in "Re-review 2026-12-01 (fix round
cb8375b0)" at the end of this file. The table below is the law as first reviewed (`6dfd8fc6`).

| manoeuvre | watch for |
|---|---|
| any climb or descent arrest | collective not coming up while sinking, with speed above 60 km/h → finding 1. Take over. Note `fc_pedal_ceiling_positive` from the status line afterwards |
| hover and slow flight, long | this is where the pedal belief can drift; a later cruise descent is where it would show |
| descent 500 → 300 (block D) | expected: ≤ 8–10 m/s, lever ≥ 25 %, levels within ~10 m |
| descent to ≤ 60 m | a firmer flare in the last 10–15 m (floor protection, N4); at ≤ 50 m a slow 2–3 m sag that recovers |
| 250 → 150 (block E) | nose up, back down mid-way, up again; speed pausing near 190 → finding 3 |
| 150 → 250, also in a climb | nose easing back with ~40 km/h still to go → finding 3 |
| terrain, "altitude 100" over a real slope (block H) | AGL sagging 20–30 m on the upslope before he climbs → finding 2. Expected at 50 m: early climb, protective |
| rolling ground (block H) | HOLD/FOLLOW changing every crest and dip (N6), each a small firm step (N7) |
| right break | collective working instead of held (N5) |
| slowing through 50 km/h in a descent | a step in sink rate (Q2) |

## Checks

- `ruff format --check`, `ruff check`: clean except the known `research/2026-10-06-unit-id-join-reduce.py`.
- `mypy src`: clean (29 files).
- `pytest tests/test_flight_control_law.py tests/test_flight_control_lua.py`: 410 passed.
- `luac5.1 -p` on all `dcs-export` Lua: clean.
- The full suite is DoD's and was not run here.

## Review Confidence

**Full read:** `law_update`, the four shapers, every `law_*` helper, `law_init_at_take`,
`law_apply_goal`, `law_outputs`, `write_outputs`, `read_measured`, `run_active_frame`, both
pedal learners, the shipped profile's values.

**Spot-checked only:** the estimator, the SAU and take/release plumbing, `flight_desired.lua`
and body-layer (not read); `plan.md` (6767 lines: read section B/C, the pedal-ceiling section,
the sortie-12 batch and its decisions, not every amendment); `alignment.md` and the debug
reports (not read in full); the 10 000-line law test file (harness and the batch's tests read,
older classes not). Findings 1–6 were each run, in the real module or the batch's own toy
plant. Finding 7 and notes N1–N5 are by reading. Nothing here was flown; DCS behaviour is the
pilot's sortie.

## Re-review 2026-12-01 (fix round cb8375b0)

Reviewed: `git diff 50d5804e..cb8375b0` on `feature/bl16-lift-vector-law`, with
`implementation-review-fixes-2026-12-01.md`. Everything is the simulated Mi-24P in the DCS
World video game.

### Verdict

**CHANGES REQUIRED — tests only, no law change.** The five law fixes (4, 5, 7, 1a, 3) are
right and change nothing outside their findings. Stopping 6 and 2 was right, and the law is
untouched for both. What is required: the finding-7 tests do not hold the read guards they
were written for (R2). The law at `cb8375b0` can be flown as it is.

Two of my own fix shapes were wrong or incomplete, and the implementer's measurements are
what showed it: finding 6 (the threshold loses the aircraft in the toy plant) and finding 1a
(R1 below).

### For the product owner

1. **Speed changes should now be one smooth nose movement.** The nose follows the speed
   reference's acceleration. Expect about 1–2° more nose at the peak (12° up for 250 → 150,
   13° down for 150 → 250) and the speed staying within ~10 km/h of its reference, where it
   was 25. Toy-plant numbers.
2. **The pedal-stop belief no longer drifts from a steady pedal** — as long as the learnt
   pedal offset (0.32, measured 0.320 and 0.322 on two sorties) is right. If that offset were
   ever wrong by more than 0.02, the belief would still run down by itself and take right
   pedal away (R1). The flown values say this is unlikely. One status field decides it after a
   flight: `fc_pedal_ceiling_positive` should read `null` or stay near 0.68.
3. **Two known gaps are flown as they were:** terrain following sags 20–30 m on an upslope at
   "altitude 100" (finding 2), and floor protection flickers at a goal at or below 50 m
   (finding 6). Both stay inside safe limits: ground avoidance at 50 m is unchanged code, and
   the hold at "altitude 50" stays within 3 m.

### Status of each finding

| finding | status | evidence |
|---|---|---|
| 4 — rate band `error/dt` | **fixed** | clamp removed → `test_a_take_in_a_fast_descent…` red; golden unchanged |
| 5 — HOLD and `asl_valid` | **fixed** | leave guard and entry guard each removed in turn → its own test red |
| 7 — non-finite reads | **law fixed; tests do not hold it** | R2 |
| 1a — ceiling learner | **fixed as specified; my shape was incomplete** | shortfall check removed → red; negative-side sign removed → red; R1 |
| 3 — nose feed-forward | **fixed** | reverted → 4 tests red; numbers below |
| 6 — floor trigger | **stopped, correctly; law unchanged** | no hunk in the floor branch |
| 2 — routine terrain following | **stopped, correctly; law unchanged** | no hunk in the look-ahead; xfail test still strict |
| 1b, Q2 | open, user decisions | — |

**Finding 3, the two things asked.** Peak nose 1–2° larger: acceptable. It is the plan's own
formula (`a_f,d = dV_ref`), the reference is tracked three times closer, and the height
excursion stays inside 10 % (278–315 m at a goal of 300; it was 279–310). The sensitivity
value 1.5 → 0.3 in the items 3+5 off-switch test: acceptable. That test only proves the knob
is connected, and on the hand profile `dv_ref` changes slower than 0.5 m/s³, so 1.5 can no
longer bind there. See N10 for what that says about the shipped knob.

**Re-recordings.** The golden and three off-switch digests changed in the finding-3 commit
only; the golden's first changed sample is the first after a speed goal. U38's digest (no
speed change) is unchanged. Consistent with the stated reason.

### New findings

**R1 — a wrong pedal write bias still walks the ceiling belief down. DEFECT (latent; not a
regression; low likelihood on flown data).** Rank: controllability.

- `flight_control.lua:5559-5586` (`pedal_ceiling_gate`), `5637-5650` (`command_for`).

The "evidence of a pin" I specified is `intended − measured > 0.02`. That residual is also
exactly a write-bias error (`offset − bias`). And a frame the ceiling learner claims is
withheld from the bias learner, so the error is never corrected while the pedal is near the
belief. The belief follows the pedal, `t_y` is clamped at the belief, the pedal follows `t_y`.

Measured in the real module, plant with **no stop**, pedal held at 0.66, law terms zeroed:

| plant offset (bias seed 0.32) | belief after 30 / 60 / 90 s | right pedal lost |
|---|---|---|
| 0.32 or 0.29 | never learnt | 0 |
| 0.35 | 0.539 / 0.406 / 0.300 (the lower bound) | 0.39 |
| 0.37 | 0.540 / 0.402 / 0.300 | 0.39 |

The pre-fix law does the same in this case, so 1a made nothing worse; it removed the drift
when the bias is right. Needs: right pedal steady within 0.05 of the belief (above ~0.63) and
a bias error over 0.02 toward the stop. For a later pass, not designed here: a stop and an
offset differ in whether the pedal *moves* when the command moves; and a claimed frame should
not starve the bias learner indefinitely.

**R2 — the finding-7 tests hold one guard of seventeen. DEFECT (tests; required).**

Each `read_measured` guard was put back to its old form in turn, and both RPM guards removed;
the suite stayed green (1560 passed) for every one: pitch, `bank_valid`, heading, position,
TAS, `w`, radar, `h`, `asl_valid`, the three angular rates, rotor RPM, engine RPM. Only the
output hold is defended. The reason: `test_a_non_finite_read_never_reaches_an_axis` asserts
"no non-finite write, mode active", and the output hold alone satisfies that. "8 of 9 fail
on the pre-fix law" was true because the pre-fix law had neither layer.

What the hold hides, measured with the pitch guard removed: after 1 s of NaN pitch the law's
state stays NaN and the pitch stick is frozen (0.158 ± wobble) for the rest of the take, mode
"active". The original defect, now silent.

Required: for each guarded read, a test that fails when that guard alone is reverted. The
shape is recovery: restore the read, change the measured value, assert the axis answers.
Added here as the pattern, for pitch: `test_the_pitch_axis_answers_again_after_a_nan_pitch_read`
(red with the pitch guard reverted, green on `cb8375b0`). Guards that cannot be given a test
should be listed as untested in the log, not left implied.

**R3 — the output hold has no exit. DESIGN QUESTION (small).** `write_outputs:4326-4329`.
If the law's state ever goes non-finite by a path the read guards do not cover, the axis is
held for the rest of the take and the status says "active". *Should an axis held for more
than about a second release the take with a spoken reason, the way a bad bank read does?*
Recommended: yes. No known path reaches it today.

**N10 — NOTE.** `goal_jerk_nose_up_mps3` (U36, 1.5) now acts on a signal that itself changes
at no more than `speed_accel_cap_mps2` per second (1.9 m/s³). Values above ~1.9 do nothing, so
the profile comment's "range 1-5, 5 = off" (`flight_profile.lua:1024-1029`) is out of date,
and `goal_jerk_edge_mps3` (5.0) no longer limits the nose-down side. The user's 1.5 still
binds. Speed changes near hover are slower to start (slew 0.5 m/s³ on a ramp, not on a step);
tests pass, unflown.

**N11 — NOTE.** After 1a, a real stop less than 0.02 below the belief is never learnt (the
shortfall cannot exceed the band, since `t_y` stops at the belief). The belief is then at
most 0.02 high and the ease's 0.05 margin covers it. Those frames now go to the bias learner.

### Findings 6 and 2: was stopping right, and is flying them safe

**Finding 6.** Stopping was right. My fix shape was wrong: I measured the flicker and never
ran the threshold. As built it reaches the ground in the toy plant; with hysteresis a −3 m/s
disturbance sinks to 27.9 m where the current law holds 46.5 m. The current law is safe to
fly: "altitude 50" lowest 47.4 m (5 %), and a −1/−3/−6 m/s disturbance at the floor recovers
to 50.2 / 49.6 / 48.1 m.

The implementer's root cause agrees with the code as I read it. While the floor binds,
`h_ref` is the measured height but `w_ref` integrates the floor's demand
(`flight_control.lua:2088-2093`, `2276`), so it winds up: that wind-up *is* the arrest (the
rate-error term). On release the reference is "plain shaper" again, so the braking ceiling
(`2309-2312`) cuts `w_ref` to about zero in one step while `a_ref_h` still brakes the old
value; `a_u_goal_s` steps by ~3 m/s² and the feed-forward follower adds only the drop.
Input to the design pass:

- The break-floor arrest tests need the wound `w_ref` *during* the bind, which is why
  "follow measured `w` throughout" broke them. The hand-back edge is the narrower place to
  look: what `w_ref` and `a_u_goal_s` the routine shaper inherits on the release step.
- The one-sided feed-forward follower (adds drops, not rises, across a gate that flips at
  step rate) is a second, separate cause and applies to any fast-toggling binding.
- Only then decide whether a trigger threshold is still wanted. `max` instead of replace
  stays a one-line item for the same pass.

**Finding 2.** Stopping was right; the review's shape left real choices open and both
prototypes show it (A climbs to 160 m and loses the goal; B overshoots 11–26 %). Safe to fly
as the known gap: nothing changed, and the protective look-ahead at 50 m clearance is the
same code that passed M3.

On the recommended shape (add a feed-forward in the AGL frame, using the ground's rise rate
at and just ahead of the aircraft): I agree with the direction. Holding an AGL over rising
ground *is* flying the ground's vertical rate, so `ground speed × slope` is the physically
right size, and it contains no goal term, so "a goal is not terrain" holds by construction
and the `a_ref_h >= 0` gate can go. Input to the design pass:

- The lead should come from the collective's measured lag (about 2 s in DCS), not from
  `terrain_tau_min_s`, which is what made prototype B ask for several times the real rate.
- Say what happens at the crest and in HOLD (feed-forward 0 in HOLD; leaving HOLD on a rise
  is already a ~10 m step, N7).
- Compare the candidate against the law at `6f77c712`, the one M3 passed on. That flight is
  the only real data for early climb, and the current gate was added after it.
- Rises only is fine as a first cut; state it as one.

### Anything broken elsewhere

Read in full at `cb8375b0`: `read_measured`, `write_outputs`, `pedal_ceiling_gate`,
`learn_pedal_ceiling`, `command_for`, `law_terrain_follow`, the band clamp and its
neighbours, `law_speed_shaper` and the `a_f_goal_s` slew with every other reader of `dv_ref`.
Nothing broken. Points checked:

- The slew reads `next_state.dv_ref` after the power balance has scaled it, so the nose and
  the reference still agree when power is short. The speed yield (`3414`) clips `dv_ref`
  after the slew; the feed-forward then lags by one step, which is harmless.
- At a take `dv_ref` and `a_f_goal_s` are both 0, so the take stays bit-exact.
- The band clamp leaves the normal case alone (reference already at the band edge gives 0).
- `asl_valid == false` (not `not`) keeps fixtures without the flag unchanged; `read_measured`
  always sets it.
- `law_is_finite` is defined above every new caller; the global list of `flight_control.lua`
  has no law helper in it. The RPM readers use an inline check because they sit above it.
- A non-finite target with no previous write leaves the axis unwritten for that frame only.

### Flight risks for the next sortie (law at `cb8375b0`)

| manoeuvre | watch for |
|---|---|
| any climb or descent arrest | collective not coming up while sinking, above 60 km/h → finding 1b (still open). Take over. Afterwards read `fc_pedal_ceiling_positive`: `null` or ~0.68 is healthy |
| hover and slow flight with a lot of right pedal, long | right pedal slowly coming off by itself with no stop reached → R1. Unlikely while the learnt offset reads ~0.32 (`bias_pedals` in the trace) |
| descent 500 → 300 (block D) | unchanged: ≤ 8–10 m/s, lever ≥ 25 %, levels within ~10 m |
| descent to ≤ 60 m | unchanged: a firmer flare in the last 10–15 m (N4); at ≤ 50 m a slow 2–3 m sag that recovers (finding 6, not fixed) |
| 250 → 150 (block E) | **changed:** one nose-up movement to about 12°, no second hump, no pause near 190. Two humps would mean the fix did not carry to DCS |
| 150 → 250, also in a climb | **changed:** nose down about 13°, no easing back with 40 km/h to go; height may dip ~20 m at 300 (as before) |
| speed changes below ~80 km/h | **new, unflown:** the start is gentler than before (N10) |
| terrain, "altitude 100" over a real slope (block H) | unchanged: AGL sagging 20–30 m on the upslope (finding 2, not fixed). At 50 m: early climb, protective |
| rolling ground (block H) | unchanged: HOLD/FOLLOW changing every crest and dip (N6, N7) |
| right break | unchanged: collective working instead of held (N5) |
| slowing through 50 km/h in a descent | unchanged: a step in sink rate (Q2) |

### Checks

- `ruff format --check`, `ruff check`, `mypy src`: clean. `luac5.1 -p` on all `dcs-export` Lua: clean.
- `pytest tests -n auto`: 1561 passed, 2 xfailed (1b non-strict; finding 2 strict). This is
  the whole aircraft-layer suite (16 s).
- Mutation: 22 single reverts, one full run each. 8 caught, 14 not (R2, plus the
  `law_is_finite(intended)` check in the gate, which is defensive and has no test).

### Review Confidence

**Full read:** the law diff, the test diff of the review file, the functions listed under
"Anything broken elsewhere", the fix log. **Run by me:** the suite, the 22 mutations, the R1
table, the frozen-axis demonstration. **Taken from the implementer's log, not re-run:** the
finding-6 and finding-2 prototype tables, the finding-3 before/after table, the locals and
upvalue counts. The golden's 15 lines were not compared value by value. Nothing was flown.
