# Review: BL-B154 amendment 12a (D12-8 to D12-12, full climbs at the best-climb speed)

DCS World video game add-on (Petrobrain, simulated Mi-24P); nothing here controls real hardware.

Branch `feature/bl-b154-one-law`, commit `d8593b2d` (diff `d8593b2d~1..d8593b2d`), built on `60869744`.
Checked against `plans/flight-law-one-law/plan.md` 1.22 (8)-(13) and Diagram 13, the Decisions block
"Amendment 12a answered 2026-12-08" and the main-loop note after it (the two concerns from the plan
check, already settled there), `plans/flight-law-one-law/alignment.md`'s amendment-12a plan check
(CONCERNS, both findings disclosed and user-accepted per the Decisions block), and
`plans/flight-law-one-law/implementation-stage1.md` "Amendment 12a build".

### Review Summary

The build matches the plan: `one_law.best_climb_kmh` (135) replaces `speed_give_floor_kmh` in the one
law's block (D12-8/D12-9), `M.speed_lift` mirrors D9-6 and cannot fight it (D12-10, proven in test
(cc) and algebraically — one `max`, one `min`, both ending at 135), `M.climb_open` gates D10-1's upper
rate by speed (D12-11), both behind switches that reduce to the digest-pinned law of 1.21 when off
(test (cd), bit for bit). "A goal is not terrain" is tested directly (cb). D12-1 to D12-7 (the pedal
and rotor protections) are parked, not built, exactly as the user accepted ("proposal 1 and 2
accepted", "Very steep terrain avoidance remains Players responsibility"). The two concerns the plan
check raised (U95/U97 narrowed below 135 km/h without saying so; D12-1's parking leaving A1's own
rank-1 check absent under 135 km/h) are both recorded as settled by the main loop, from the user's own
words, directly in the plan's Decisions block — so they are not open against this review.

aircraft-layer checks (symlinked `.venv` from the main checkout for this run, not committed):
`ruff format --check`, `ruff check`, `mypy src` (strict) all pass; `fast-tests.sh aircraft-layer`:
**2197 passed, 16 xfailed**. `test_flight_law_one_lua.py` alone: 512 passed, 15 xfailed.

One required fix: the "ask is read at the commanded speed, never the speed flown" property —
load-bearing for the no-self-feeding/no-hunting guarantee the plan states in words — has no test
pinning it. The implementer's own counterfactual run (ask read at the speed flown instead of the
commanded one) stayed green on (bz), (bx), (cd) and the trace test. That is a real gap, not a
hypothetical one, on a safety-relevant property (an ask that could feed itself as speed rises is
exactly the "cannot hunt" guarantee the design rests on).

The listed implementer departures (bz at 38% not 33%; (ca)'s identity case on the 15% flank, not the
(bz) ground; (cb) over flat ground with a grid, not the sea; the ground's track ask for an AGL goal
only) are each disclosed with a concrete reason and are correct readings of D9-6's own convention or
genuine findings from running the counterfactual — none is a required fix. The test moves beyond the
plan's own re-pin list ((bk) losing the 45% flank, (bf), (bb)'s counterfactual) are disclosed by name
with old/new values and reasons in the "What moved" table; (bk)'s loss is consistent with U102 (ground
over ~30-35% at the 135 km/h bound is the player's) and is not silent, even though the plan's own
re-pin list named only (bb) and (bg). This is a plan omission the implementer caught and disclosed,
not a required fix, but worth a line to the user below.

### Required Fixes

- **No test pins "ask is read at the commanded speed, not the speed flown."** D12-10's own text states
  this is why the lift "cannot feed itself... and cannot hunt" — the climb the ground needs grows with
  speed, so reading `ask` from the speed actually flown (which the lift itself is pushing up) would be
  a feedback loop. The implementer's counterfactual (changing the read from commanded to flown) passed
  every existing test for this amendment, including the trace test. Add a test that commands a speed
  under 135 km/h, drives the speed flown away from the commanded speed (e.g. mid speed-up, or with the
  aircraft already faster than commanded from momentum) on ground that asks more than the routine
  climb, and asserts `ol_lift_w`/the lift stays pinned to the value `M.ground_climb` gives at the
  *commanded* speed, not the instantaneous IAS. This is squarely in scope for this amendment (it tests
  an existing line of code, not new behaviour) and is cheap: a direct call to the `speed_lift` path
  with `commanded != ias` inputs, or a `step_references`-level test with `inp.ias` set away from the
  commanded speed, suffices.

### Optional Refinements

- The plan's own re-pin list (1.22 (11): "Re-pinned by name: (bb) and (bg)") did not anticipate that
  (bk)'s 45% flank would stop passing at the 135 km/h bound. The implementer caught and disclosed this
  correctly, but a one-line note back into the plan's re-pin list (or a dated addendum) would close the
  gap for the next reader who checks only the plan, not the implementation notes (optional — the
  Decisions block and U102 already cover the user-facing side of this).
- `bench/ground_line.py`'s re-run at 135 km/h (plan 1.19 (5), "As answered a third time") shows several
  rows going under 40 m or losing ground entirely (a 25% flank at every speed/altitude, several legs)
  that `bench/floor_135.py` (the plan's own primary bench, modelling D12-10/D12-11) does not. The build
  notes already say why: `ground_line.py`'s aircraft climbs a flat 8 m/s at every speed and models
  neither the speed-lift nor the climb-open mechanism this amendment adds, so it understates what the
  built law actually does. Nothing here should stop card 10 — `floor_135.py`, the bench that does model
  the built mechanisms, passes the 25% flank and the degraded rows are an artifact of the simpler
  bench, not a regression in the shipped law. Worth saying to the user in those words rather than
  leaving the two bench tables to be reconciled by inspection.
- Couplings (`best_climb_kmh` vs `min_take_ias_kmh` and the 280 km/h cap) are documented but not
  asserted; the in-flight range (120-150) keeps every live value safely between them, so this is not a
  defect, just worth knowing if the profile's static default (135) is ever hand-edited outside that
  range at the top level (`ONE_LAW_KEYS` already refuses an out-of-range in-flight write).

### Verdict

APPROVED WITH MINOR FIXES — the one required fix (a mutation test for the commanded-speed-not-flown
property) should land before card 10, since it pins a stability property the design depends on and
the fix is small; everything else observed is disclosed, user-accepted, or optional.

### Review Confidence

Full read of the plan's 1.22 (8)-(13) text, Diagram 13, the Decisions block and main-loop note, the
alignment.md plan check and whole-plan check for amendment 12a, and implementation-stage1.md's
"Amendment 12a build" section in full. Read the changed `flight_law_one.lua` functions (`speed_lift`,
`climb_open`, `speed_for_ground`, the `step_references` call sites) directly rather than trusting the
implementation notes' description. Spot-checked the test file for the named test functions (bx-cd) and
confirmed none pins the commanded-vs-flown-speed property, matching the implementer's own disclosure.
Did not re-run the Lua toy benches (`bench/floor_135.py`, `bench/ground_line.py`) myself; relied on the
implementation notes' reported numbers, which are internally consistent with the plan's own bench
table (1.22 (8)) and the Decisions block's U102 acceptance.
