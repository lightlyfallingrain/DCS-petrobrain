---
name: fresh-seat-read-vs-stale-poll-pattern
description: BL-B123 -- two CrewState reads in the same poll loop deliberately differ in staleness (flying clamp reads pre-poll, effector role reads fresh); check which one a new gate should use
metadata:
  type: project
---

`body.py`'s poll loop reads `CrewConsole.current_crew_state()` **twice** in the same poll, on
purpose, with different staleness:

- `runner.run_once(flying=..., seat=...)` reads `_crew_state_before_poll`, deliberately **one poll
  stale** (BL-16's existing lag, so a flight-control dispatch mid-flight is never raced).
- `advance_effectors(..., role=...)` reads `current_crew_state()` **fresh**, because the
  `SEAT_PILOT`/`SEAT_COPILOT` effector triggers fire a few lines earlier in the *same* poll, off
  that poll's own just-updated `parked_flight_state` -- using the stale pre-poll value there made a
  seat-change trigger fire in a poll whose own sequence-file role lookup disagreed with it.

This was caught by a real test going red (`test_seat_changes_fire_seat_copilot_then_seat_pilot`),
not found by inspection -- the Implementer's own account in `implementation.md` (Notable Discovery
2) names the test and the fix. **When reviewing anything that reads crew/seat/flight state at more
than one point inside the same poll, check which staleness each read site needs and why** -- a gate
added next to an existing stale read is not automatically wrong, but it is exactly the kind of thing
that goes wrong silently (same poll, two readings, no test forcing them to agree) unless something
exercises the same-poll ordering, not just each read in isolation.

See also [[fast-tests-mislabeled-as-full-suite]] from the same branch, a different (documentation,
not timing) issue on the same review.
