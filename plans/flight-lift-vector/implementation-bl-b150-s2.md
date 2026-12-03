# Implementation: BL-B150 Stage 2 (the nose comes first)

Petrobrain is a hobby add-on for the DCS World video game; the Mi-24P, its controls and its flight
law are simulated. Plan: `plan.md`, "BL-B150 — fast breaks", Stage 2. Stages 3-6 not started.

### Files Changed

- `aircraft-layer/dcs-export/Petrobrain/flight_control.lua` — `law_pitch_stick` (the pitch stick,
  one source for the written output, the anti-windup estimate and the guard, with the nose-up rate
  bound), `law_nose_guard`, the guard in `law_update`, trace field `nose_guard=`, source bit 16.
- `aircraft-layer/dcs-export/Petrobrain/flight_profile.lua` — `nose_up_rate_max_*` (4),
  `nose_guard_*` (6).
- `aircraft-layer/tests/` — `test_flight_control_law.py`, `test_flight_control_law_s14_2026_12_01.py`,
  `test_flight_control_lua.py`.
- `aircraft-layer/CLAUDE.md`, `body-layer/ROADMAP/BL-B151.md` (locals: main chunk 175/200,
  `law_update` 162/200).

Comments pruned: none beyond the two lines the helper replaced.

### Where the plan was wrong or contradicts itself

1. **"Both silent in every flight that passed" holds for the guard, not for the bound.** Over the
   mode 1 traces at 150 km/h and above (scratch script, nothing committed) the bound would have
   limited the stick in 9.0 % of sortie 14b's routine steps, 7.1 % of 14c's, 4.0 % of 15a's (0.5 %
   of 14a's), and 30-36 % of the break and protection steps. The guard would have lit outside the
   upsets and the BL-B146 wobble only twice (14b, 10.4 and 10.8 deg/s, level 1), with the lever not
   rising. So 2a is a real change in ordinary flight.
2. **6 deg/s is what the stick asks for, not what the nose does.** The P term asks `k_theta / k_q`
   per degree, but the rate term divides it: 0.06 of aft stick at the reference flight's 60 deg/s
   per 1.0 settles near 60 x 0.06 / (1 + 60 x 0.01) = 2.2 deg/s, until the trim (at most 0.045 /s)
   adds to it. The plan's "6 deg/s from -20 deg is about 2.5 s" is therefore optimistic. Inferred
   from the table, which also says a held aft step diverges past 2 s, so the real nose is faster
   later. Not settled without a flight.
3. **The bound also limits the aft stick that stops a nose still FALLING.** With forward stick in
   the trim and the lead (a raise at 250 puts in up to 0.29 per 1.0) the P term can return 0.06;
   only the rate term and the slow trim do the rest. In the toy plant this matters when the counter
   is larger than the aircraft's own response: power-limited climb, counter on, coupling -0.1, dips
   to -4.3 m/s (-2.3 without the bound). At the measured coupling (-0.22 to -0.29) the dip is the
   same with and without.
4. **A deceleration overshoots about 1 deg more** in the toy plant (250 -> 200, q_gain 40: peak 8.6
   against 7.2 deg uncoupled, 6.6 against 5.8 at -0.25): the nose comes up later, so the trim
   charges longer (its clamp is 3 deg, the bound 2). U56 expected "a little later", not more.
5. **"At 80 km/h it is unchanged" contradicts "30 deg/s at 100 and below".** 30 deg/s is 10 deg of
   error; the plan's test uses 12. Built to the number (it is in the text and the table): 0.30 of
   aft stick at 12 deg under instead of 0.36, unchanged inside 10 deg. Tested as such.
6. **A guard shortfall hands on nose-up too.** Under protection and in a break the existing chain
   turns any shortfall into `theta_speed_give` and a lower speed reference, both toward nose-up,
   which is the wrong way while the nose runs away. Small (at most 0.5 deg/s per 1.0 /s of
   shortfall, and the trim is frozen past 10 deg of nose error). Left as the plan says; Stage 3.7
   removes the speed give in a break. Routine flight has none.

None was worked around; 1-4 are for the plan's owner before Card B.

### Choices where the plan was open

1. **A missing Euler rate is guard off,** not the body-rate fallback the pitch loop uses. Only before
   the estimator primes; the body rate is what the plan says would trip it falsely.
2. **The guard drops a raise still owed** (`u_c_lag`), as the RPM ease does: otherwise "may not rise"
   would let the lever climb for another 0.4 s.
3. **The stick read is the one being written** at the start of the step (the last target, this
   step's measurements), clamped to the stop, so a threshold of 1.0 turns that clause off.
4. **No hysteresis**, as planned. A lowering already faster than the ease is not slowed, and is no
   shortfall.
5. **Bad constants:** a missing, non-finite or non-positive nose-up rate is no bound; a speed band
   that makes no sense reads as slow; a missing or non-finite guard threshold is never reached; an
   ease rate that makes no sense only holds.
6. **Trace:** only the guard's level. "The nose bound in use" in the list is read as Stage 3.7's
   lower bound; this stage's bound follows from `ias=`. The body rate is left to
   `chore/ref-flight-telemetry`, as in Stage 1.

### Existing tests altered

| test | before | after | why |
|---|---|---|---|
| `test_climb_with_power_to_spare_reaches_speed_during_the_climb` | uncoupled plant, counter on | `_S12_COUPLED_LUA` (`stick_per_uc` -0.25) | uncoupled with the bound the lever touches 0.9997 (bound 0.999; 0.903 without); coupled 0.814 |
| `test_power_limited_climb_shares_the_power` (**"kept green" in the plan**) | uncoupled, counter switched off by Stage 1 | `_S12_COUPLED_LUA`, counter on again | uncoupled, counter off, the bound alone gives -1.29 m/s after 5 s (bound 0; 1.15 without); coupled 0.41 |
| `test_level_acceleration_does_not_switch_the_power_balance_on_and_off` (the s14 file) | uncoupled, counter on | `_S12_COUPLED_LUA` | uncoupled with the bound 4 flips (bound 2); coupled 2. Still catches its defect: 6 with the soft share off, 10 with the persistence off too |
| BL-B147 golden lines (15; read by two tests) | — | `dbg_nose_guard=0` added to each | a new state key; every line is identical without it (checked by script) |
| hand profiles in two files | — | Stage 2 off values added | a new constant |

No bound moved. The three plant changes are **not** a removed premise in the plan's sense; they are
reported for the user's decision. The reason: those plants had no pitch response to the lever, so
Stage 1's counter had nothing to cancel, and 2a limits the stick that used to take it back out. The
coupling is the measured one (0.22 at 200, 0.29 at 250) and the one Stage 1's ring test uses. At
-0.1 and -0.15 the power-limited climb fails with the bound (and at -0.15 and -0.2 without it), as
Stage 1 noted: no pattern, nothing tuned.

### Tests Added

- `TestBlB150Stage2NoseUpRateBound` — aft stick by speed (fails with the bound off), slow flight
  unchanged inside 10 deg, nose-down bit-identical, full forward stick, the rate term unbounded,
  the anti-windup estimate, non-finite speed and constants.
- `TestBlB150Stage2NoseGuard` — the table, silent below 150, steady banked turn, raise stopped and
  the owed part dropped, ease at 0.3 /s by rate and by stick, through the one-way window, never
  slows a lowering, RPM ease rules, the shortfall reaches the bank ease, non-finite inputs.
- `test_bl_b150_stage_2_nose_guard_is_appended_last_and_filled` — the trace field.

### Checks

- ruff format --check / ruff check (`src`, `tests`): pass. (One file under `research/` fails both, as
  before; outside the command.)
- mypy src: pass. `luac5.1 -p`: both Lua files.
- pytest, whole aircraft-layer suite: 1892 passed, 1 xfailed (1802 before). `fast-tests.sh` finds no
  venv inside a worktree, so the whole suite (17 s) was run with the root's.
- **Mutations:** 22 (bound, blend, sign, anti-windup, guard, owed raise, body rate, speed gate, stick
  sign/clamp/finite, bit, shortfall, ease sign, non-finite guards): each turned tests red. File
  restored, checksum equal.
- **Off values:** every state key, `%.17g`, 6 runs of 1,800 steps (speed and height, break and
  re-break at 250, slow-down to hover; coupling 0 and -0.25): identical to the law before
  (`f2a9e7c3`). Stage 2 on differs in 3 of the 6 (both speed runs, the coupled break).

### Not tested in DCS

Everything: flown with Stage 3 on Card B. Its row B13 repeats Card A's A1 and A2, where items 1 and
4 above would show.

### Notable Discoveries

- Items 1-3 above: a clamp on a P term's error is not a clamp on the rate, and limits recovery too.
