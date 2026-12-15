### Performance Review

Batch: BL-B154, all of Stages 0-8 (the one flight law) · main...HEAD (base `582f2986`, tip at review time; merge base `main`)

### Scope checked

`git diff main...HEAD -- aircraft-layer body-layer` and the Lua-5.1 compile-time ceilings on
every file in `aircraft-layer/dcs-export/Petrobrain/` touched by this branch:
`flight_control.lua` (now the dispatcher only — the second law and ~3700 lines were removed at
Stage 8), the new `flight_law_one.lua` (the one law, now the only law, 2883 lines),
`flight_signals.lua` (new, the shared estimator's signal histories), `flight_step_aid.lua` (new,
a testing aid), `flight_profile.lua`, `debug_api.lua`, `Export.lua` (module loading only), plus
body-layer's `belief/flight_authority.py`, `belief/flight_control.py`, `body.py` and the poll
loop. Checked against the once-per-change cadence (root `CLAUDE.md` "Agents") and this role's own
memory for this module (`.claude/agent-memory/performance-reviewer/`), most directly
`bl16-law-update-local-ceiling-escalated`, `bl16-cumulative-frame-cost-negligible`,
`bl16-m3-terrain-projection-wrong-frequency`, `bl16-lv3-hover-blend-bounded-scalar-cost`.

### Findings

#### Lua-5.1 compile-time ceilings — relieved, not just monitored

- **Location:** `flight_control.lua` main chunk; `flight_law_one.lua` (new file); `run_active_frame`/`run_flight_control`.
- **Risk:** the 200-local / 60-upvalue ceilings are a *compile-time hard failure*, not a slowdown — the escalating trend tracked across five prior memory entries (`bl16-law-update-local-ceiling-escalated`) had `flight_control.lua`'s main chunk at 175-176/200 (87-88%) before this branch.
- **Measured independently** with `luac5.1 -p -l -l` on the worktree tip (not taken on the implementation notes' word): `flight_control.lua` main chunk **134/200 (67%)**, down from the pre-branch 175/200 — the second-law removal (Stage 8) more than undid the growth the prior five entries tracked. `run_active_frame`: 4 params + 37 locals = 41 locals/function-frame (not the module ceiling), **37/60 upvalues**. `run_flight_control`: **40/60 upvalues**. `flight_law_one.lua`'s own main chunk (99 functions, mostly small pure helpers): **37/200 (18.5%)** — nowhere near either ceiling, and the largest single function inside it (`M.update`, the law's per-step function) carries well under 60 upvalues by the same measurement.
- **Action:** MONITOR, lifted from "overdue" to ordinary — the split this stage did (extracting the law into its own module, deleting the second law entirely) is exactly the architectural relief the prior five entries were asking for, not a workaround. Re-measure at the next amendment to this file; no split is owed today.

#### `flight_law_one.lua`'s per-step allocation shape — same pattern this codebase already accepts

- **Location:** `M.update` (law step, gated to `law_hz` ≈ 30 Hz via `law_due()`), `M.outputs` (every DCS frame, ≈140 Hz).
- **Risk (checked, not credible at today's scale):** `M.update` does a shallow `pairs`-copy of the whole law state table (`copy(state)`) plus several small per-call tables (`controls`, `rows`, `base`, `lo`, `hi`, up to three `{s=,l=,c=}` row tables, `want`, `omega_star`) — none fixed-capacity, all freshly allocated every call.
- **Why not NOW:** this is the same shape and roughly the same table count the prior law (`law_update`) carried, already measured cumulatively negligible (~130 µs of CPU per second against a multi-millisecond frame budget, `bl16-cumulative-frame-cost-negligible`) and explicitly re-confirmed clean of new allocation through LV-3 (`bl16-lv3-hover-blend-bounded-scalar-cost`). `M.update` still runs at the gated ~30 Hz rate, not every frame; `M.outputs` is a single 4-field table at 140 Hz, the same shape previously measured at ~0.04 µs/call. Nothing in this diff changes the call-rate structure that made the prior measurement negligible.
- **Action:** MONITOR. Re-open only if a future amendment adds a per-frame (140 Hz, unconditional) allocation that scales with a count rather than a fixed small field set — the thing to watch for is a repeat of the terrain-projection shape (`bl16-m3-terrain-projection-wrong-frequency`), not more scalar/table churn at the already-accepted 30 Hz rate.

#### `flight_signals.lua` — fixed-capacity ring buffers, gated correctly

- **Location:** `M.sample`, called from `flight_control.lua`'s `est_sample` on every estimator step (`law_hz`, every mode — per the module's own doc comment).
- **Observation:** every history (`hist_new`/`hist_push`) is a fixed `HIST_CAPACITY` (32) ring, matching the already-approved `est_ring_*` shape (`bl16-lv-estimator-ring-buffers-confirmed-fixed`) rather than a growing table or an O(window) refit. `hist_box`/`hist_diff`/`hist_rate_over` are all bounded loops (≤32 iterations) over fixed small arrays. One small table (`ctl = {}`, 4 keys) is allocated fresh per call — the same scale of churn already accepted at this call rate.
- **Action:** none. This module is the pattern the memory base already asks for, applied correctly to new code; no finding to log beyond confirming it.

#### `flight_step_aid.lua` and `debug_api.lua` additions — testing aids, gated off by default

- **Location:** `flight_step_aid.offsets`/`M.advance` (per-frame `copy(state)` while armed); `debug_api`'s `ONE_LAW_KEYS`/`profile_slot` (command handling, not per-frame).
- **Observation:** `flight_step_aid` is armed only by a one-shot flag file read at load (`M.ARMED`), false by default; `run_active_frame` checks `flight_step_aid.ARMED` before ever calling `offsets`, so the disarmed (normal-flight) cost is one boolean check. `debug_api`'s new key tables are static, built once at module load, and only consulted on an explicit profile-set command from the collector — not a per-frame cost at all.
- **Action:** none required. Flagged only to record that both were checked, since both are new files on this branch.

#### `flight_law_one.trace_fields` — larger `string.format`, same gate as before

- **Location:** `flight_law_one.lua:2832` (`M.trace_fields`, ~80 fields); call site `flight_control.lua:1994-1998`.
- **Observation:** this call is behind both `FLIGHT_TRACE_ENABLED` (the debug flag) and `ran` (the law actually stepped this frame, i.e. the same `law_hz` ≈ 30 Hz gate as `M.update`) — confirmed by reading the call site, not assumed from the function's size. This is more fields than the prior law's trace (the diff adds amendments' worth of `ol_*` fields over several stages), but the gating is unchanged from the already-accepted pattern (`bl16-cumulative-frame-cost-negligible`'s own note on `flight_trace_log`'s gated write).
- **Action:** MONITOR only in the sense any debug-flag-gated cost already carries — not a normal-flight cost, and not new in kind.

#### Body-layer poll-loop changes — reordering and new O(1) decisions, no new cost

- **Location:** `body.py`'s `_run_crew_text_poll_loop` (pedal-binding speech moved after the desired-state refresh so it can read `fd_ias`); `belief/flight_authority.py`'s `decide_pedal_binding_speech`/`_take_over_cap_speech`.
- **Observation:** both are O(1) dict/field reads and string formatting, same shape as the functions they extend, called once per poll (not per DCS frame). No loop over a growing collection, no new I/O.
- **Action:** none.

### Verdict

**APPROVED**

The one structural risk this role has been tracking across the whole BL-16/BL-B150/BL-B154
sequence — the Lua-5.1 compile-time local/upvalue ceilings — was relieved by this batch's own
Stage 8 removal of the second law, not merely avoided for one more pass: `flight_control.lua`'s
main chunk dropped from 175-176/200 to 134/200, independently re-measured with `luac5.1 -p -l -l`.
Every new file (`flight_signals.lua`, `flight_step_aid.lua`) follows this codebase's already-
established allocation patterns (fixed-capacity ring buffers, flag-gated testing aids). No new
per-frame allocation that scales with a count was found; the one per-step allocation shape that
exists (`M.update`'s state copy and small row tables) is the same shape and call rate already
measured negligible for the law it replaces.
