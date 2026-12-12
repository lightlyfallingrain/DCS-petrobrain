### Performance Review

Batch: BL-20 "fly to mark N" (D6/D8), heading only — ported without scan mark · cad9a332..b7241082

Context: Petrobrain is a hobby add-on for the DCS World flight-simulation video game; "fly to
mark N" steers the simulated co-pilot toward a game map point, nothing here touches real
hardware. Target: body-layer's per-poll runtime path, 1 Hz (`_DEFAULT_POLL_INTERVAL_S = 1.0`,
`body.py`), no hard real-time budget in this phase (that starts once Petrobrain Runtime work
begins) — the controlling concern is "no per-request allocation on hot paths" / "work at the
wrong frequency", assessed against a 1 Hz cadence, not a per-frame one.

### Findings

#### Per-poll cost when no goal is active
- **Location:** `CrewConsole.drain_mark_flight` (`body-layer/src/belief/crew_console.py:4783`),
  called unconditionally every poll from `body.py:7682`.
- **Risk:** none credible. `goal is None` is checked first and returns `[]` immediately — one
  attribute read and a comparison. This matches the "about nothing" bar exactly, and mirrors the
  same-shape `drain_events`/`drain_brain`/`drain_pending_positional_replies` hooks already on
  this loop.
- **Action:** NONE.

#### Per-poll cost when a goal is active
- **Location:** `decide_mark_flight` (`body-layer/src/belief/mark_flight.py`), called once per
  poll via `drain_mark_flight` while `mark_flight_goal` is not `None`.
- **Risk:** allocates two `GeoPosition` dataclasses and one new `MarkFlightGoal` dataclass per
  poll, plus `range_m`/`bearing_deg`/`angular_delta_deg` — all closed-form trig (`atan2`, one
  `sqrt`, a couple of subtractions), no I/O, no loop over any collection. At 1 Hz this is a
  handful of small object allocations per second, not per frame — several orders of magnitude
  below anything that would show up against a 1 Hz budget, and there is no hard real-time
  constraint at this layer yet. Not a credible risk at realistic scale (one active goal at a
  time; nothing here scales with contact count, world-model size, or theatre size).
- **Action:** MONITOR. Worth a second look only if this pattern (new dataclass per poll per
  active goal) gets replicated across several concurrent standing goals at once — it isn't today
  (one `mark_flight_goal` slot on `CrewConsole`, mutually exclusive with the modes it drives).

#### Heading re-issue frequency over the wire
- **Location:** `decide_mark_flight`'s deadband gate (`MARK_FLIGHT_HEADING_DEADBAND_DEG`, default
  5.0°) plus `_drive_mark_flight_heading`'s one-shot transition fields
  (`flight_control_goal_transition` / `ai_pilot_goal_transition`).
- **Risk:** none credible. A new heading is sent to the aircraft layer only when the live bearing
  has drifted ≥5° past the last one actually issued (`angular_delta_deg(...) >=
  MARK_FLIGHT_HEADING_DEADBAND_DEG`), and `test_reissues_only_past_the_deadband`
  (`body-layer/tests/test_mark_flight.py`) pins this. Combined with the 1 Hz poll cadence, the
  wire is bounded to at most one mark-flight heading write per poll, and typically far fewer
  while approaching a mark on a steady course. This is exactly the "re-issue only on threshold
  crossing, not every tick" shape the project's tuning docstring (`mark_flight.py`) states as its
  own rationale, and it is the right mechanism — no flooding risk.
- **Action:** NONE.

#### Overflight declaration and goal clearing
- **Location:** `decide_mark_flight`'s `past_cpa` check (CPA threshold or range-increasing).
- **Risk:** none. One comparison per poll; `says` (and therefore the goal clear + "Over mark N."
  speech) fires exactly once per goal's life. No redundant re-computation, no recomputation of
  anything that could instead be event-driven — this already is event-driven (fires once, on the
  state transition).
- **Action:** NONE.

### Verdict
APPROVED
