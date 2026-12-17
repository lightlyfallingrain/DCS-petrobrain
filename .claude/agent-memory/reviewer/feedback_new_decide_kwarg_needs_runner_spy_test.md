---
name: new-decide-kwarg-needs-runner-spy-test
description: a new keyword on a pure decide()-style function with a no-op default leaves the run_once wiring untested — every unit test passes with the caller passing the wrong value; require one runner-level spy test
type: feedback
---

When a change adds `foo: bool = True` (a no-op default) to `optic_policy.decide` or a similar pure
function, and `body.py`'s `run_once` computes the real value, the new unit tests all call the pure
function directly. Nothing then checks what `run_once` passes: a wrong variable there passes the
whole suite.

**Why:** BL-B169 review pass 1, 2026-12-17: `sight_usable` (gyros aligned and commanded area in
reach) had 15 tests, none at runner level; mutating the caller to pass `True`, or `observ_observed`
instead of the alignment-aware value, broke the user's U3 and D12 without a failing test. Fixed by
spying `body_module.decide_optic` (the precedent spy test for sight legs already existed in
`test_body.py`).

**How to apply:** for every new parameter whose real value is computed in `run_once`, ask for one
spy test per distinct input state, and mutate the caller once to confirm it fails.
