### Performance Review

Batch reviewed: `1a66cf9c..39e09306` (video game add-on, DCS World Mi-24P/Petrovich — no real
hardware). Per-frame `flight_control.lua` (aircraft-layer, runs inside DCS's Export environment —
no hard real-time budget yet per `CLAUDE.md`, but still a hot per-frame path worth tracking) and
per-poll `belief/effector_engine.py` (body-layer).

Commits: `b9d27c14` (pedal-ceiling domain fix), `e26cd717` (climb_commanded direction fix),
`236a31a7` (w_ref braking-distance ceiling, adds a `sqrt` per frame), `39e09306` (two more trace
fields), `886efa6a` (SAU effector snapshot now conditional on `blind_write`).

### Findings

#### `w_ref` braking-distance ceiling — new `math.sqrt` per frame (236a31a7)
- **Location:** `law_update`, vertical channel section B — `local w_ref_ceiling = math.sqrt(2.0 *
  math.max(alt_accel_cap, 1e-6) * math.abs(err_h))`, guarded by `if a_ref_is_plain_shaper`.
- **Risk:** none credible. One libm `sqrt` call on scalars already in registers, no table/string
  allocation, executed only while a plain (non-protective) vertical shaper is active — the same
  cost class as the `dv_ref` ceiling the speed channel already carries (2026-11-25, same pattern,
  already accepted). Mirrors an existing mechanism rather than adding a new one.
- **Action:** MONITOR only in the sense that any further per-frame math additions should keep
  landing as scalar ops, not table/closure allocation — not because this one is a problem.

#### Pedal-ceiling domain fix — net cost reduction (b9d27c14)
- **Location:** `law_update`, pedal-ceiling domain block (top of function) and the low-speed yaw
  integrator clamp further down.
- **Risk:** none. Removes a `law_is_finite` check and an addition (`write_bias_pedals`,
  `pedal_physical_last`) that were a domain-error double-correction; replaces with a direct read of
  `state.pedal_total`. Strictly cheaper, not a regression.
- **Action:** none.

#### `climb_commanded` direction fix (e26cd717)
- **Location:** `law_apply_goal`, altitude-goal branch.
- **Risk:** none. Adds one comparison (`goal.alt_m > state.h_ref`) behind an existing `if
  effective_alt_ref == "agl"` branch that was already evaluating the goal. Not in `law_update`'s
  locals count (different function) and not in a loop.
- **Action:** none.

#### Trace line: two more fields (`terrain_routine`, `ias`) in `format_trace_line` (39e09306)
- **Location:** `format_trace_line`, called from the estimator-sample block in `run_active_frame`.
- **Risk:** none at runtime. The whole call site is gated on `FLIGHT_TRACE_ENABLED` (confirmed:
  `if ran and FLIGHT_TRACE_ENABLED then flight_trace_log(format_trace_line(...))`), so the extra
  `string.format` args and `tostring()` calls — the only allocation here — never run in normal
  flight. Only cost when a debug card explicitly turns tracing on, where string-building cost is
  expected and accepted.
- **Action:** none.

#### SAU effector snapshot now conditional on `blind_write` (886efa6a)
- **Location:** `belief/effector_engine.py::advance`, trigger-run pass and the ad-hoc write path.
- **Risk:** this is a performance *improvement*, not a new risk — flagged here because the diff
  touches a per-poll hot path. A `SwitchRow`/ad-hoc write whose effector is `blind_write` with no
  `condition` now skips `client.read_args(...)` entirely instead of issuing a readback it never
  uses and then blocking on `EFFECTOR_CONDITION_READBACK_WAIT_S` (sim-time) for it. Net effect:
  fewer round-trips per poll for the exact rows (SAU channel presses) that most need to land every
  poll without stalling. `effector_def` is also no longer re-fetched from `registry.get` a second
  time for the same row (reused from the `needs_snapshot` computation) — one fewer dict lookup per
  `SwitchRow`, immaterial on its own but correctly batched rather than duplicated.
- **Action:** none — net win, no regression surface (unchanged rows with a `condition` or a
  non-`blind_write` effector still read as before).

#### Lua local-count ceiling — re-measured as the prior pass's MONITOR asked
- **Location:** `law_update` (lines 1166–2645 this tip), Lua 5.1's 200-local-per-function ceiling
  (hard compile-time error, not a runtime failure).
- **Measurement:** recounted directly on both ends of the range (`1a66cf9c` and `39e09306`) by the
  same methodology the 2026-11-29-s3 pass used (named `local` declarations + 5 params). Both sides
  give **153/200 (76.5%)** — unchanged. This batch removed two locals from the pedal-ceiling fix
  (`write_bias_pedals`, `pedal_physical_last`) and added two (`pedal_law_last`, `w_ref_ceiling`);
  the new `effective_alt_ref` local belongs to `law_apply_goal`, a different function, not counted
  against `law_update`'s budget.
- **Risk:** the trend across the last four passes is 139 → 145 → 153 → **153** (this batch is the
  first in the series to add zero net locals to `law_update`), so the climb has paused rather than
  continued — consistent with this batch being domain-correction and one mirrored ceiling rather
  than new state. Still worth tracking since three of the last four batches did grow it.
- **Action:** MONITOR, unchanged threshold from the prior pass — flag to Architect/Implementer if
  `law_update`'s local count crosses ~90% (180/200), at which point splitting part of it into a
  called-with-locals helper becomes the right move. Not reached; not approaching faster than
  before.

### Verdict
APPROVED
