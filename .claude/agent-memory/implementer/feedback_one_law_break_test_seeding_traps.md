---
name: one-law-break-test-seeding-traps
description: BL-B154 amendment 16 (breaks; DCS video game add-on) -- a break's alt_goal_m set directly on state without seeding the take at that height saturates a_u via the generator's own catch-up error, not the floor scenario under test; a bankmin sample window must start after the roll-in (3.5-4.5 s per D16-0), not at a fixed early t; law_break_roll_out must be a pure function (no module-local read inside it) or it is untestable in isolation; a hand-rolled T.run_case-style loop needs the written-command table in T.step's own {s,l,c,d} shape, never the init_at_take COMMAND shape {pitch,roll,collective,pedals}
metadata:
  type: feedback
---

Two traps met building and testing BL-B154 amendment 16 (plan 1.27, breaks), both found only by
running the toy/direct-call harness and instrumenting, not by reading the code:

1. **Setting a break's `alt_goal_m` directly on `state` (bypassing `law_apply_goal`) without
   seeding the `take()` at that same height makes the test measure the generator's own catch-up
   error, not the scenario.** `ref_h` starts at the take's height and travels toward a new goal
   at its own bounded pace; jumping the goal straight to a far-away value (take at 500 m, goal
   set to 10 m) produces a huge position error that saturates `a_u` at its clamp ceiling
   (`a_u_d_up_max_g * GRAVITY`, 9.81 in the shipped profile) regardless of the real floor/sink
   values fed in afterward. Found by instrumenting `a_lo`/`a_u`/`a_need_binds` directly inside
   `step_wanted` and seeing `a_u = 9.81` on every single step no matter how the sink was varied.
   **Fix:** seed `take(measured_at({ h_m = X, w_mps = Y }))` at the scenario's own height/sink
   first, so `ref_h` starts there, then set the break's goal to match -- no jump, no catch-up
   error polluting the result.

2. **A `bankmin` (or similar "steady state") sample window must start after the roll-in, not at
   a small fixed `t`.** D16-0's own base table says a 40° roll-in takes 3.5-4.5 s at 150-200
   km/h; a window opened at `t > 2.0 s` catches the climb-out itself (bank ~12° at 200 km/h,
   `dir=1`, `lift_short_test=0.4`) and reads as "the bank eased" when nothing has eased yet --
   the steady turn (after 5 s) reads ~39-40° on the identical run. Always cross-check a sample
   window's start against the base table's own measured roll-in time for that case, not a round
   number.

3. **A `law_*` function that reads a module local directly cannot be tested by calling it
   standalone** -- the module local starts `nil` in a fresh script load, so the function always
   takes its "else" branch and the test is vacuously green regardless of the formula inside it
   (this project's "show the red" rule). `law_break_roll_out` (D16-5) was first written reading
   `fc_break_stamp_alt`/`fc_applied_stamp_alt` directly, matching the plan's own wording
   ("checked by the caller"); refactored to be pure (no module local inside it) before writing
   any test, with the stamp-gating moved to a thin wrapper (`seam_break_roll_out`) that the seam
   calls and that owns the module-local read/write. Every other `law_*` function in
   `flight_control.lua` already follows this "pure function, explicit state table" shape
   (`test_flight_control_law.py`'s own stated convention) -- a new one should too, by default,
   not as an afterthought once it turns out untestable.

4. **A hand-rolled multi-break-sequence driver (needed for (dn): a new goal issued mid-run,
   which `T.run_case`'s single `goal` callback cannot do) must build the written-command table
   in `T.step`'s own shape.** `T.run_case` uses two different table shapes for what looks like
   the same thing: `init_at_take`'s `command` argument is `{pitch, roll, collective, pedals}`
   (`COMMAND`'s own shape), but `T.step(p, written)` reads `written.s/.l/.c/.d` -- passing the
   first shape to `T.step` crashes inside it (`seen[ax]` nil, `one_law_toy.lua:424`) because `s`,
   `l` etc. are simply absent. `T.run_case` itself gets this right by building `written` fresh
   from `L.outputs`'s own `{s=out.pitch, l=out.roll, c=out.collective, d=-out.pedals}` right
   after `init_at_take`, before the first `T.step` call -- copy that exact shape when writing a
   driver that cannot use `T.run_case` itself.

**Why:** 1 and 2 would have shipped a passing test that measured the wrong thing entirely (a
generator transient, not the law); 3 would have shipped a test that could never go red; 4 is a
crash, not a silent wrong answer, but costs the same debugging detour each time it recurs.

**How to apply:** for any further one-law break/height-goal test, seed the take at the test's own
height before setting any goal; cross-check a "steady" sample window against the base table's own
timing; before writing a test for a new `law_*` function, check whether it reads a module local --
if so, refactor to pure + a thin wrapper before the test, not after it fails mysteriously; and for
any driver that reimplements part of `T.run_case`'s own loop, copy its exact `written` construction
rather than reusing `init_at_take`'s `command` table for `T.step`. Related:
[[one-law-slow-flight-traps]], [[bench-diff-by-recording-lua-driver-outputs]].
