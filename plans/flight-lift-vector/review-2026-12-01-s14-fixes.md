# Review: sortie-14 fixes 1, 3a, 3b (mode 1 law, BL-16), 2026-12-01

Petrobrain is a hobby add-on for the DCS World video game. Everything below is about the simulated
Mi-24P's mode 1 flight-control law in that game. Nothing here controls real hardware.

Branch `feature/bl16-lift-vector-law`, reviewed at `9eb2a04b` (base `17336584`). Spec:
`debug-2026-12-01-s14.md`. Build log: `implementation-s14-fixes.md`. User's words:
`docs/acceptance/2026-11-30-sortie-feedback.md`, "Sortie 14".

### Review Summary

All three fixes match the note's shapes, line for line. No other law code changed. Each
demonstration test is red with its own fix reverted and green with it, and the other two tests
are unaffected (checked by mutation, below). The four re-recorded digests are legitimate.
Reverting fix 1 alone restores all four old digests exactly, and 3a and 3b change none of them.
The main loop's decision to drop the diagnosis's 3b test is sound.

I found no defect on any of the three specific worries:

- **Worry 2 (3b removes the floored bound in a released break).** I built a case where it
  matters: the floored bound acts in 9–251 frames of a break. The consequence is an unflyable
  reference during the released break, not weaker floor protection. At the next bind the
  reference is *higher* (a_u_d 3.3 vs 1.5 m/s²). The log's stated reason is wrong, though (NOTE 1).
- **Worry 3 (3a's 0.8 /s cap).** It cannot slow a limit. Every rank-1 guard acts after it.
- **Worry 4 (fix 1 rewriting `a_ref_final`).** It never runs on a protective frame. The scoping
  makes that true, and a measurement confirms it.

Checks at `9eb2a04b` (aircraft-layer is the only subproject touched):

| check | result |
|---|---|
| `ruff format --check` | pass (only the known `research/2026-10-06-unit-id-join-reduce.py` finding) |
| `ruff check` | pass (same known finding) |
| `mypy src` (strict) | pass, 29 files |
| `luac5.1 -p` on every `dcs-export` Lua file | pass |
| tests touching the law (`-m "not slow"`) | 719 passed, 2 xfailed |
| whole suite | 1608 passed, 2 xfailed |

`fast-tests.sh` could not find a venv inside the worktree, so the same selection was run by
hand with the main checkout's venv.

Invariants: there are no writes to DCS, no data files and no new dependencies. There are no new
behaviour constants either: the fixes reuse `collective_ff_rate_max_per_s`, `w_ref_lead_max_mps`
and `alt_accel_cap_routine`. aircraft-layer has no tuning loader in any case. No comment was
pruned, and the dated blocks next to fix 1 are intact.

**Mutation evidence.** Each fix was removed in a scratch copy of the law, and the three s14 tests
were run against each copy:

| law | fix-1 test | 3a test | 3b test |
|---|---|---|---|
| shipped | pass | pass | pass |
| without fix 1 | **fail** (2.4 s wrong sign) | pass | pass |
| without 3a | pass | **fail** (6.77 /s) | pass |
| without 3b | pass | pass | **fail** (12.0) |

**Digests.** The four values recomputed per variant:

| variant | 3_5 | 4 | 6 | U38 |
|---|---|---|---|---|
| shipped | 6f6bd80a | aeab7d44 | e6aeb29a | 231fda9e |
| without fix 1 | c0ce7c55 (old) | f3875b84 (old) | 50e83266 (old) | d7156efb (old) |
| without 3a / without 3b | = shipped | = shipped | = shipped | = shipped |

So fix 1 alone accounts for all four. The note missed U38 because that test checks the digests
in sequence and stops at the first one that changes, as the log says. The comments next to each
digest say why it was re-recorded.

### Findings

**NOTE 1: Worry 2 answered. 3b's placement removes a bound that does act, and the log's reason
for calling that harmless is false.**

The log calls the change harmless "with the collective held well off its stop". But the break's
hold can drive the collective *onto* the bottom stop. If the break starts during a descent with
the collective on the routine floor (−0.5), the hold is −0.5 − 0.55 = −1.05, clamped to −1. I
built that case in the toy plant. The plant has a weak downward collective (`P.k_down = 6`) and a
+4 m/s updraft for 6 s. It enters a 90° break at 217 km/h, descending to 100 m AGL. I also built
six variants of it.

- **The bound acts.** The pre-3b floored bound (`w_ref ≥ w − 2`) would have acted in 9–251
  frames per break, in 5 of the 7 constructions.
- **Without it the reference cannot be flown.** In the shipped law `w_ref` reaches −13.9 m/s
  while the aircraft sinks 2 m/s on the stop, and `h_ref` runs 60 m below the aircraft. Before
  3b it stayed within 2 m/s.
- **The floor arrest gets stronger, not weaker.** At the next floor bind (t = 9.47 s, h 218.7,
  sinking 12.4):

| law | `w_ref` at the bind | `a_u_d` at the bind | height at t = 13 s |
|---|---|---|---|
| shipped | −4.8 | 3.3 m/s² | 179.0 m |
| floored bound restored | −10.8 | 1.5 m/s² | 177.1 m |

The reason is geometric. A reference that runs *below* the aircraft carries `h_ref` to the goal
(never below the break floor) before the aircraft gets there, so the shaper is already braking
when the aircraft binds. The s14c defect was the opposite shape. A reference running *above* a
sinking aircraft never meets its goal, so it stays wound until the bind. I found no state where
the missing lower bound weakens floor protection. Nothing else reads `w_ref` in a released break:
`a_u_d` is weighted by `1 − break_release`, and the vertical feed-forward is gated off in a break.

Restoring the bound as a separate `if` after the chain changes no test and no digest. The three
s14 tests, the s14 break numbers and all four digests come out identical. So **no test defends
the bound in a released break, either way.**

*Recommendation:* keep the code as built. Correct the stated reason in the log, or in the 3b
comment, which is silent on precedence. The reason is not "the collective is well off its stop";
it is "a reference below the aircraft brakes on its own before a bind". Restoring the bound would
make the bind weaker in the one case I could build.

**NOTE 2: Worry 3 answered. The 0.8 /s cap cannot slow a needed reduction.**

- The cap changes `u_c_rate_nominal` before the one-way clamp and before every rank-1 guard.
  The guards act after it.
- The rotor-RPM warning ease is a `min(…, −0.3)` applied afterwards. It is slower than the cap
  and still wins, whatever either value is set to. Measured with the RPM forced to 80 %: the
  in-break drop is 0.30 /s, the ease rate.
- The pedal-ceiling ease sets `pedal_binding`, which zeroes `w_hold`, so 3a is off for it.
- Blade stall and the engine schedule only cap *rises*.
- The law has no over-torque guard. If one is added as a `min` like the RPM ease, it would also
  act after 3a.
- The roll-in's own planned drop measures 0.14–0.30 /s at 150, 217 and 280 km/h, so the cap
  never touches it.
- A negative nominal still adds no shortfall.

The fix also turned out to matter more widely than s14c. In a sweep of 54 breaks (150/217/280
km/h; 90/120/180°; extra sink 4/6/9 m/s; 1 s and 2 s vertical lag), the law without 3a stepped
the collective down at up to **38.6 /s** (280 km/h, 180°). With 3a the drop is 0.80 /s everywhere.

*Coupling, optional to act on:* `collective_ff_rate_max_per_s` now also sets the vertical
feed-forward follower's rate. Tuning one changes the other. A line in the profile's comment
would say so.

**NOTE 3: Worry 4 answered. Fix 1 never rewrites a protective frame.**

- **By construction.** The block is gated on `a_ref_is_plain_shaper`, which excludes floor,
  terrain, routine-terrain and pedal binding. On a bind frame `a_u_goal_s = a_ref_final`
  directly, with no jerk ramp, so nothing carries over from a rewritten frame before it.
  `a_ref_final` has no reader after the shaper other than `a_u_goal_s`. The sink wall and the
  routine collective floor sit in `law_update` and are untouched.
- **Measured** with an instrumented copy, across six scenarios:
  - zero rewrites on bind frames;
  - zero rewrites inside a break (90° at 217 km/h, 150 km/h with a deep sink, 280 km/h);
  - 311 rewrites in each of a 100 km/h descent and a 100 km/h climb, as intended.

The log's "fix 1 moves the 90° break 183.1 → 182.4 m" was measured before 3b. With 3b in, fix 1
does not act in that break at all.

Fix 1 also acts at speeds of 150 km/h and above, wherever the ceiling binds at a small error (the
U38 bumps at 200 km/h). It is the same mechanism, and it is consistent with the user's *"Should
start leveling off a bit sooner"*.

**NOTE 4: the main loop's test decision is sound. One optional tightening.**

The +1.21 m/s at the near-level re-bind is exactly `max(w + lead, 0)`. That is the governor's
designed lead, not a wound reference. Across all 20 binds of `_S14_BREAK`, the most `w_ref`
exceeds `max(w_before + lead, 0)` by is **0.033**. Without 3b the same measure is **12.0**.

*Optional:* assert that invariant at **every** bind, rather than filtering to sinks deeper than
2 m/s. This is option (a)'s first form, and it would cover 20 binds instead of 19. Also assert
that at least one bind occurred. Today the maximum starts at −99, so a future change that removes
the deep binds would pass the test without testing anything.

**NOTE 5: records out of date (optional, one line each).**

- `implementation-s14-fixes.md` still says "Decision needed", "stays `xfail(strict=True)`" and
  "3 xfailed". `9eb2a04b` superseded all three: option (a) was taken and the suite has 2 xfails.
- The s14 test module's docstring says each test "is marked `xfail`". Only fix 2's test still is.
- The 3b comment says bind frames are exempt. It does not say that pedal-binding and
  routine-terrain frames in a break are capped too. Both are correct: one is an ease and the
  other is not protective.

**NOTE 6: for the re-fly card.**

- **The pitch wobble may shrink, but not go away.** 3a makes the collective step a ~1.5 s
  ramp; it does not remove the drop. The on/off switching of floor protection (3c) is still
  there, with 20 binds in the toy 90° break.
- **3b costs a little break height in some cases.** In the 54-break sweep it gives up at most
  1.1 m of lowest break height (280 km/h cases). It gains up to 4.6 m elsewhere, and every case stays
  within 7 m of the 200 m break floor. This is the trade the note named, and the user has said
  ~100 m lost in a break is acceptable.
- **Seen while probing, not caused by these fixes.** The weak-collective plant went 25 m under
  its break floor (139.6 vs 165 m) with every variant of the law, 3b or not. It is toy-plant
  territory, but it belongs to the 3c / finding-6 design pass.

### Required Fixes

None.

### Optional Refinements

- NOTE 1: correct the stated reason for 3b's precedence in the log or comment.
- NOTE 2: one line on the coupling of `collective_ff_rate_max_per_s`.
- NOTE 4: tighten the kept 3b test to the every-bind invariant, and add the "at least one bind"
  assert.
- NOTE 5: bring the log, the docstring and the 3b comment up to date.

### Verdict

APPROVED

### Review Confidence

Full read of the diff, the note and the log, plus the surrounding law (the shaper's floor,
ceiling, band and governor blocks, and `law_update`'s collective chain through the rank-1 guards).
All conclusions about behaviour are toy-plant (`_S12_PLANT_LUA`) measurements, so they show
direction and rough size, not DCS numbers. Acceptance is the user's re-fly of sortie 14's three
parts on `feature/bl16-lift-vector-law`.
