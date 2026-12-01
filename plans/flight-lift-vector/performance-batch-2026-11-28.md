### Performance Review

This batch (BL-16 lift-vector law, video game add-on: Petrobrain for DCS World, Mi-24P
flight-control law reviewed here is a simulated game system). Tip reviewed: `c7f3d2ef`, diff range
`aa9dc4e0..c7f3d2ef`, scoped to `aircraft-layer` and `body-layer/src` per the orchestrator's brief.
No hard real-time budget applies yet (Petrobrain Runtime has not started); the bars are the
standing ones from `plan.md`/prior performance passes: no needless per-frame allocation, no
redundant query, work gated to the frequency it actually needs. Prior verdicts for LV-0..LV-3/M3:
`performance.md`, `performance-lv3.md`, `performance-m3.md`, `performance-bl16-full.md` (all
APPROVED/APPROVED — MONITOR), carried forward and re-checked rather than assumed.

Commits in scope (`git log aa9dc4e0..c7f3d2ef -- aircraft-layer body-layer/src`): LV-2 rework
(break/floor fix, `99a4f8df`), low-speed yaw authority amendment (`40ab8c8d`, `77ff7295`), floor
protection "needed means needed" (`bd9a29b3`), and two body-layer-only fixes (SAU-take retry
widening, `a9abc3da`/`15235ea7`; Mode 2 "slow down" step-speed fix, `c9cb44d7`). Three research/
investigator commits touch no production code.

Frequency map, confirmed by reading call sites, not the plan's prose: `law_update` still runs at
`law_hz` (~30 Hz, `run_active_frame`'s own gating, unchanged this batch). `command_for` /
`write_outputs` still run every DCS frame (~140 Hz, confirmed at `flight_control.lua:4096/4110/
4209` — all three call sites are the unconditional per-frame write). The `flight_desired.lua`
getter calls remain edge-triggered. `flight_profile.lua` stays static per-aircraft config, no
per-frame function added. The body-layer additions (`decide_pedal_binding_speech`, the SAU-take
retry check) run at poll rate, not DCS frame rate.

### Findings

#### Floor protection's `floor_binding`/the three-way `a_ref_final` combination — scalar, in `law_update`, correctly rated

- **Location:** `law_update` (`flight_control.lua:1301-1403` area in the new numbering, the
  `floor_for_arrest`/`sink_now`/`stopping_margin_m`/`floor_binding`/`pedal_binding` block and the
  `terrain_binding or floor_binding or pedal_binding` combinations downstream of it).
- **Risk:** none credible. Every new term is scalar arithmetic over locals (`math.max`, one
  division, one multiply) — no table, string, or closure allocation. Confirmed directly in the
  `luac5.1 -l` listing for `law_update`'s closure: zero `NEWTABLE` instructions anywhere in its
  1437-instruction body except the pre-existing `next_state` `pairs`-copy at the top (unchanged by
  this batch). At `law_hz` (~30 Hz) this is a few dozen extra floating-point ops, immaterial next
  to the existing function body.
- **Action:** none.

#### `pedal_ceiling_gate`/`learn_pedal_ceiling`/`command_for`'s pedals special-case — runs every frame, one conditional table alloc, bounded to a rare edge

- **Location:** `pedal_ceiling_gate`/`learn_pedal_ceiling` (`flight_control.lua:3812-3851`),
  called from `command_for` (`:3866-3900`), which `write_outputs(command_for(...))` calls every
  DCS frame (~140 Hz) at all three call sites.
- **Risk:** low, and already the project's existing pattern. `command_for`'s new branch adds one
  extra `read_axis` call and, on the `pedals` axis only, a call into `pedal_ceiling_gate`. Measured
  directly in the bytecode: `pedal_ceiling_gate` is 65 instructions / 3 upvalues / 10 slots, and
  contains exactly one `NEWTABLE` (source line 3825, `fc_write_bias_anchor.pedals = { value =
  written, t = t }`) — reached only on the anchor-reset branch (the written command drifted outside
  `write_bias_settle_band`), not every frame. This is the same settle-anchor mechanism the
  pre-existing `learn_write_bias` already runs for every other axis, duplicated rather than
  factored out (per the implementer's own comment) — not a new allocation *pattern*, the same one
  running one more time per settle event. `learn_pedal_ceiling` itself (46 instructions, 2
  upvalues) has zero `NEWTABLE`/`CONCAT` — pure EMA arithmetic.
- **Action:** none. The anchor-reset table allocation is bounded by `write_bias_settle_s`
  (settle-time gated, not per-frame) and mirrors a mechanism already accepted at this frequency.

#### Lua upvalue/local budget — re-measured directly this batch, as the prior reviewer flagged, headroom intact but `run_active_frame` moved

- **Location:** `luac5.1 -l` on tip `c7f3d2ef`, measured independently:
  - `law_update`: **9/60** upvalues (was 8/60 at the LV-3 pass), 139 named locals.
  - `run_active_frame`: **37/60** upvalues (was 34/60 at LV-3) — the jump is the new
    `measured.pedal_ceiling_positive`/`pedal_ceiling_negative`/`write_bias_pedals` merge this
    batch adds (`flight_control.lua:3969` area), each a `GETUPVAL` read of a new module-level
    table.
  - `run_flight_control`: **38/60** upvalues, unchanged from LV-3.
  - Module-level locals (`main` chunk): **132/200** (up from 124 at LV-3 — `fc_pedal_ceiling`,
    `pedal_ceiling_gate`, `learn_pedal_ceiling`, plus a few more module locals this batch adds).
  - `command_for`: 8/60 upvalues; `pedal_ceiling_gate`: 3/60; `learn_pedal_ceiling`: 2/60;
    `write_outputs`: 7/60 — all comfortably clear.
- **Risk:** none now. `run_active_frame` moved from 57% to 62% of its own 60-upvalue ceiling, the
  largest single-batch jump measured across the LV series so far, but still well inside the Lua
  5.1 hard ceiling (`reference_lua51_60_upvalue_ceiling` memory). `run_flight_control` (63%) is
  unchanged and remains the function nearest its own ceiling.
- **Action:** MONITOR, same posture as the LV-3 pass, with the added note that `run_active_frame`
  is now the function moving fastest toward its ceiling, not `run_flight_control` — re-measure both
  at the next stage that adds cross-module state merged into `measured`.

#### `decide_pedal_binding_speech` and the SAU-takeover retry check — poll-rate, not frame-rate; bounded

- **Location:** `belief.flight_authority.decide_pedal_binding_speech` (new, called once per poll
  from `body.py`'s crew-text poll loop); the `sau_takeover_retry_until_sim` retry branch in the
  same loop (`body.py`, the `elif runner.sau_takeover_retry_until_sim is not None` block).
- **Risk:** none. `decide_pedal_binding_speech` is two `Optional[bool]` comparisons on an
  already-constructed dataclass, no allocation, called once per poll (not per DCS frame — body-
  layer polls at its own, far lower rate). The SAU retry branch's steady-state cost is one `in`
  check against a small dict (`runner.effector_state.runs`) and two comparisons, and only runs at
  all while a takeover retry window is open (bounded to `SAU_TAKEOVER_RETRY_WINDOW_S`, ≤120 s,
  after a takeover edge — a rare event, not a standing per-poll cost). No per-request
  allocation on this path either way.
- **Action:** none.

#### Carried-forward MONITOR items from prior passes — re-checked, unchanged by this batch

- **Estimator every frame, every mode** — this batch adds no new per-frame `LoGet*` call; the
  new `measured.pedal_ceiling_*`/`write_bias_pedals` fields are module-local reads, not DCS calls.
  MONITOR, unchanged.
- **Flag-gated per-frame trace `flush()`** — unchanged shape, still MONITOR, debug-only testing-aid
  cost per root `CLAUDE.md`'s framing.
- **Pre-existing `GetDevice(0)` read growth** — not touched by this batch. MONITOR carries forward.

### Verdict
APPROVED — MONITOR

Every new hot-path addition in this batch (floor protection's trigger/combination in `law_update`
at `law_hz`; the pedal-ceiling learner/gate special-case in `command_for`/`write_outputs` at frame
rate; the body-layer poll-rate additions) is scalar arithmetic or a bounded, event-gated table
allocation reusing an existing mechanism — no new per-frame allocation on the steady-state path, no
new redundant query, no new blocking work on any hot path. The Lua upvalue/local budget was
re-measured directly with `luac5.1 -l` as the prior reviewer's MONITOR item asked: `law_update`
9/60 upvalues, `run_active_frame` 37/60 (up from 34/60 at LV-3 — the fastest-moving function this
batch), `run_flight_control` 38/60 (unchanged), module-level locals 132/200. All four stay well
inside Lua 5.1's hard ceilings; `run_active_frame` and `run_flight_control` are the two to
re-measure at the next stage rather than assume, since both are now past 60% of their own
60-upvalue ceiling. Nothing here blocks Reviewer/Security/DoD.
