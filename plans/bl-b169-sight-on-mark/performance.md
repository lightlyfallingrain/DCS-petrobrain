### Performance Review

Batch: Stages 1–3 + review fix · `aa1b3da6..33688d61`

Video game add-on context: Petrobrain is a hobby add-on for the DCS World flight-simulation video
game. **Self-review** — Performance Reviewer role performed by the main loop under
`/non-agentic-workflow`, from the diff.

Hot path: `ConsolePerceptionRunner.run_once`, once per poll (~1 Hz). Everything else here is
per-command (Lua rule, `param.observ`) or per-poll O(1) (`drain_pending_point_request`).

### Findings

#### Sight legs moved before `decide_optic`
- **Location:** `body.py` `run_once`.
- **Risk:** none new — the same three `_sight_in_regard_sweep` calls ran every poll before; they are
  now assigned to locals and reused for `sight_usable`. Count of calls per poll unchanged (3).
- **Action:** none.

#### Scan-mark box branch in `_sight_in_regard_sweep`
- **Location:** `body._sight_in_regard_sweep`.
- **Risk:** same `search_pattern` call as a sector leg; legs whose band misses the box return early
  without calling it, so a mark scan is at most as expensive as the default search.
- **Action:** none.

#### Out-of-regard binocular remainder for a mark box / compass scan
- **Location:** `body._sight_out_of_regard_sweep`.
- **Risk:** previously empty for these scans; now one `search_pattern` per out-span (≤ 2) per poll
  when part of the area is outside the gimbal — the same cost a straddling single o'clock already
  had. Bounded, per poll, no allocation beyond the step list.
- **Action:** MONITOR (only if poll time is ever profiled as tight).

#### `decide` masking
- **Location:** `optic_policy.decide`.
- **Risk:** two `dataclasses.replace(OpticState)` per poll while the sight is not usable — trivial
  beside the existing per-poll `replace` calls on the same state.
- **Action:** none.

No measurement taken: no new loop, no new query, no I/O; call counts were read from the diff, not
reasoned.

### Verdict

APPROVED
