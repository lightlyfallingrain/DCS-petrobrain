---
name: poll-loop-fresh-vs-prepoll-state
description: body.py's poll loop reads CrewState at two different timings on purpose -- pick the one that matches what your new code is reacting to, not whichever is already in scope
metadata:
  type: feedback
---

In `body-layer/src/body.py`'s `_run_crew_text_poll_loop`, `crew_console.current_crew_state()` is
read at **two different points in the same poll iteration**, and they are not interchangeable:

- Early, before `runner.run_once(...)` — deliberately the *previous* poll's seat/has_controls
  (`_crew_state_before_poll`), because `run_once`'s `flying` clamp must not race this poll's own
  flight-control dispatch, which has not run yet.
- Later, after `runner.parked_flight_state = advance_parked_flight_state(...)` and
  `crew_console.parked_flight_state = runner.parked_flight_state` (around where seat-change
  triggers `SEAT_PILOT`/`SEAT_COPILOT` fire) — this poll's own freshly-updated state.

**Why: a role lookup that needs to agree with a trigger fired in the same poll must read state
after that trigger's own update, not reuse an earlier variable just because it's in scope and
cheap.** On `[[BL-B123]]` Stage 5, threading `role=` into `advance_effectors` by reusing the
early `_crew_state_before_poll.seat` variable (already in scope, looked like the obvious choice)
broke `test_seat_changes_fire_seat_copilot_then_seat_pilot`: the `SEAT_PILOT` trigger fired off
the *post-update* seat, but the role lookup used the *pre-update* (stale, one-poll-lagged) seat —
disagreeing about which seat Petrovich was in during the exact poll the seat changed.

**How to apply**: before passing a seat/crew-state-derived value into new code in this poll loop,
check *where in the function* the thing you're gating also fires or updates, and read state at
the matching point — grep for `_crew_state_before_poll`/`previous_seat`/`parked_flight_state =` to
see the two update points, not just the nearest prior `current_crew_state()` call.
